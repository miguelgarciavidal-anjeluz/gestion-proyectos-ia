"""Inferencia independiente del framework web. Conserva las reglas de service.py original.

Reglas de negocio originales: tx_amount, historical_amount e incorparation_days deben ser > 0, si no -> fraud=None.
Ampliación: valores negativos o no finitos en cualquier campo también -> None (antes pasaban al modelo).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import pandas as pd

POSITIVE_ONLY = ("tx_amount", "historical_amount", "incorparation_days")

def check_payload(payload: dict, api_fields: dict) -> str | None:
    """Devuelve None si es válido o el motivo del rechazo de negocio. Lanza TypeError si no es numérico."""
    if set(payload) != set(api_fields):
        raise TypeError(f"campos esperados {sorted(api_fields)}; recibidos {sorted(payload)}")
    for k in api_fields:
        v = payload[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise TypeError(f"{k} debe ser numérico")
        if not math.isfinite(v):
            return f"{k} no es finito"
        if v < 0:
            return f"{k} negativo"
        if k in POSITIVE_ONLY and v <= 0:
            return f"{k} debe ser > 0"
    return None


class PredictionService:
    def __init__(self, bundle: dict, metadata: dict | None = None):
        self.pipeline, self.threshold = bundle["pipeline"], float(bundle["threshold"])
        self.features, self.api_fields = list(bundle["features"]), dict(bundle["api_fields"])
        self.metadata = metadata or {}

    @classmethod
    def from_path(cls, model_path: str | Path) -> "PredictionService":
        p = Path(model_path)
        meta_f = p.with_name("metadata.json")
        return cls(joblib.load(p), json.loads(meta_f.read_text()) if meta_f.exists() else {})

    def _frame(self, payload: dict) -> pd.DataFrame:
        row = {self.api_fields[k]: payload[k] for k in self.api_fields}
        return pd.DataFrame([row], columns=self.features)

    def predict_proba(self, payload: dict) -> float:
        return float(self.pipeline.predict_proba(self._frame(payload))[0, 1])

    def predict(self, payload: dict) -> bool | None:
        """True/False según el umbral del modelo (antes se usaba model.predict => 0.5); None si el dato es inválido."""
        if check_payload(payload, self.api_fields) is not None:
            return None
        return self.predict_proba(payload) >= self.threshold
