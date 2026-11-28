"""Entrenamiento y evaluación. Refactor de randomForestModelAML.py conservando su lógica:

  * Pipeline(ColumnTransformer[StandardScaler + OneHotEncoder] -> RandomForest(n_estimators=300, random_state=42))
  * split train/test estratificado 80/20 y, dentro de train, split train/validación (1/3) para elegir el umbral
  * umbral por búsqueda incremental (regla idéntica a find_best_threshold) y fallback 0.5
  * métricas: Accuracy, Precision, Recall, F1, ROC_AUC, Specificity, CV 5-fold e IC95 % del recall
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, make_scorer, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


class ModelEvaluator:
    def __init__(self, name, model):
        self.name = name
        self.model = model
        self.threshold_fallback = False

    def fit(self, X_train, y_train):
        self.model.fit(X_train, y_train)

    def predict(self, X, threshold=0.5):
        p = self.model.predict_proba(X)[:, 1]
        y = (p >= threshold).astype(int)
        return y, p

    def metrics(self, y_true, y_pred, y_prob):
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
        return {
            "Model": self.name,
            "Accuracy": accuracy_score(y_true, y_pred),
            "Precision": precision_score(y_true, y_pred, zero_division=0),
            "Recall": recall_score(y_true, y_pred, zero_division=0),
            "F1": f1_score(y_true, y_pred, zero_division=0),
            "ROC_AUC": roc_auc_score(y_true, y_prob),
            "Specificity": tn / (tn + fp),
            # extras para el quality gate (go/no-go de la documentación)
            "FPR": fp / (fp + tn) if (fp + tn) else 0.0,
            "FNR": fn / (fn + tp) if (fn + tp) else 0.0,
            "alert_rate": float(np.mean(y_pred)),
            "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn), "n": int(len(y_true)),
        }

    def find_best_threshold(self, y_true, proba, search: dict):
        """Misma regla que el original: sólo avanza si F1 y Precisión mejoran a la vez y superan los mínimos."""
        best = (0, search["min_f1"], search["min_precision"])
        for t in np.arange(search["start"], search["stop"], search["step"]):
            pred = (proba >= t).astype(int)
            f1 = f1_score(y_true, pred, zero_division=0)
            precision = precision_score(y_true, pred, zero_division=0)
            if f1 > best[1] and precision > best[2]:
                best = (t, f1, precision)
        if best[0] == 0:
            print(f"No se encontró mejor valor para el modelo {self.name}, se deja threshold con valor "
                  f"{search['fallback']}")
            self.threshold_fallback = True
            best = (search["fallback"], 0, 0)
        return best


@dataclass
class TrainResult:
    bundle: dict
    metrics: dict
    validation: dict
    n_train: int
    n_validation: int
    n_test: int


class PLDEvaluatorModels:
    def __init__(self, df: pd.DataFrame, params: dict):
        self.params = params
        d = params["data"]
        self.target, self.features = d["target"], d["features"]
        self.X, self.y = df[self.features], df[self.target].astype(int)
        self.model = None

    def _build_pipeline(self) -> Pipeline:
        cat = self.X.select_dtypes(include=["object", "string"]).columns.tolist()
        num = [c for c in self.X.columns if c not in cat]
        prep = ColumnTransformer([("num", StandardScaler(), num), ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])
        m = self.params["model"]
        clf = RandomForestClassifier(n_estimators=m["n_estimators"], n_jobs=m["n_jobs"], random_state=self.params["seed"], max_depth=m["max_depth"], min_samples_leaf=m["min_samples_leaf"])
        return Pipeline([("prep", prep), ("clf", clf)])

    def preprocess(self):
        t, seed = self.params["training"], self.params["seed"]
        train_X, self.X_test, train_y, self.y_test = train_test_split(
            self.X, self.y, test_size=t["test_size"], stratify=self.y, random_state=seed)
        self.X_train, self.X_validate, self.y_train, self.y_validate = train_test_split(
            train_X, train_y, test_size=t["validation_size"], random_state=seed,
            stratify=train_y if t["stratify_validation"] else None)

    def run_models(self) -> TrainResult:
        t, seed, name = self.params["training"], self.params["seed"], self.params["model"]["name"]
        pipe = self._build_pipeline()
        ev = ModelEvaluator(name, pipe)
        ev.fit(self.X_train, self.y_train)
        _, prob = ev.predict(self.X_validate)
        threshold, best_f1, best_prec = ev.find_best_threshold(self.y_validate, prob, t["threshold_search"])
        threshold = round(float(threshold), 2)
        print(f"Model: {name} Threshold: {threshold}, Best f1 score: {best_f1}, Best Precision: {best_prec}")
        pred, prob = ev.predict(self.X_test, threshold=threshold)
        m = ev.metrics(self.y_test, pred, prob)

        scoring = {
            "accuracy": "accuracy",
            "prec": make_scorer(precision_score, average="macro", zero_division=0),
            "f1": make_scorer(f1_score, average="macro", zero_division=0),
            "roc_auc": "roc_auc",
            "recall": make_scorer(recall_score, average="macro", zero_division=0),
            "recall_bin": "recall",       # recall de la clase fraude (una sola pasada; antes era un 2º cross_val_score)
        }
        cv = cross_validate(pipe, self.X, self.y, cv=StratifiedKFold(t["cv_folds"], shuffle=True, random_state=seed),
                            scoring=scoring)
        scores = cv["test_recall_bin"]
        mean_score, std = float(np.mean(scores)), float(np.std(scores, ddof=1))
        n = len(scores)
        margin = float(stats.t.ppf(1 - 0.025, df=n - 1) * (std / np.sqrt(n)))
        m["CV_ROC_AUC_MEAN"] = float(cv["test_roc_auc"].mean())
        m["CV_ROC_AUC_STD"] = float(cv["test_roc_auc"].std())
        m["threshold"] = threshold
        m["threshold_fallback"] = ev.threshold_fallback
        m["intervalo_confianza"] = f"({mean_score - margin:.4f}, {mean_score + margin:.4f})"
        m["margin_error"] = margin
        m["standard_deviation"] = std
        self.model = ev.model
        bundle = {"pipeline": ev.model, "threshold": threshold, "features": self.features,
                  "api_fields": self.params["data"]["api_fields"], "name": name}
        validation = {"best_f1": float(best_f1), "best_precision": float(best_prec), "n": int(len(self.y_validate))}
        return TrainResult(bundle, m, validation, len(self.X_train), len(self.X_validate), len(self.X_test))


def train_model(df: pd.DataFrame, params: dict) -> TrainResult:
    ev = PLDEvaluatorModels(df, params)
    ev.preprocess()
    return ev.run_models()
