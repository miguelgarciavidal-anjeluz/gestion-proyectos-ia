"""Datos: generador sintético (stand-in), validación (data tests) y manifiesto de versión."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd


def generate_synthetic(n_rows: int, seed: int, features: list[str], target: str) -> pd.DataFrame:
    """Dataset SIMULADO con el esquema del entrenamiento original (5 variables + IS_FRAUD).

    Orden de `features`: saldo inicial, monto, ingresos, histórico, días de incorporación.
    Sólo sirve para demostrar el pipeline cuando no se dispone de resultados.csv.
    """
    rng = np.random.default_rng(seed)
    income = rng.lognormal(10.2, 0.6, n_rows)
    balance = rng.lognormal(9.5, 1.0, n_rows)
    hist = income * rng.uniform(0.02, 0.25, n_rows)
    days = np.clip(rng.exponential(900, n_rows), 1, 9000).round().astype(int)
    ratio = rng.lognormal(0.0, 0.9, n_rows)
    tx = hist * ratio
    score = 2.21 * (ratio > 3.0) + 1.8 * (tx / balance > 0.6) + 1.5 * (days < 150) + 1.2 * (tx / income > 0.45)
    fraud = score >= 2.2
    flip = rng.random(n_rows) < 0.01                    # 1 % de ruido de etiqueta
    fraud = np.where(flip, ~fraud, fraud)
    return pd.DataFrame({
        features[0]: balance.round(2), features[1]: tx.round(2), features[2]: income.round(2),
        features[3]: hist.round(2), features[4]: days, target: fraud.astype(int),
    })


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"ok": self.ok, "errors": self.errors, "warnings": self.warnings, "stats": self.stats}


def validate_dataframe(df: pd.DataFrame, features: list[str], target: str, rules: dict) -> ValidationReport:
    """Pruebas automatizadas de DATOS: esquema, tipos, nulos, rangos, etiqueta, balance, duplicados, volumen."""
    r = ValidationReport()
    missing = [c for c in features + [target] if c not in df.columns]
    if missing:
        r.errors.append(f"schema: faltan columnas {missing}")
        return r
    extra = [c for c in df.columns if c not in features + [target]]
    if extra:
        r.warnings.append(f"schema: columnas extra descartadas del entrenamiento {extra}")

    r.stats["n_rows"] = int(len(df))
    if len(df) < rules["min_rows"]:
        r.errors.append(f"volumen: {len(df)} filas < mínimo {rules['min_rows']}")

    for c in features:
        if not pd.api.types.is_numeric_dtype(df[c]):
            r.errors.append(f"tipo: {c} no es numérica ({df[c].dtype})")
    if r.errors:
        return r

    null_frac = float(df[features + [target]].isna().mean().max())
    r.stats["max_null_fraction"] = null_frac
    if null_frac > rules["max_null_fraction"]:
        bad = df[features + [target]].isna().sum()
        r.errors.append(f"nulos: {bad[bad > 0].to_dict()}")
        return r

    if not np.isfinite(df[features].to_numpy(dtype=float)).all():
        r.errors.append("rango: valores no finitos (inf)")
    for c in features:
        n_bad = int((df[c] < rules["min_value"]).sum())
        if n_bad:
            r.errors.append(f"rango: {c} tiene {n_bad} valores < {rules['min_value']}")

    if not set(df[target].unique()) <= {0, 1}:
        r.errors.append(f"etiqueta: {target} debe ser binaria 0/1, hay {sorted(df[target].unique())[:5]}")
    else:
        rate = float(df[target].mean())
        r.stats["fraud_rate"] = round(rate, 4)
        lo, hi = rules["fraud_rate_range"]
        if not lo <= rate <= hi:
            r.errors.append(f"balance: tasa de fraude {rate:.4f} fuera de [{lo}, {hi}]")

    dup = float(df.duplicated().mean())
    r.stats["duplicate_fraction"] = round(dup, 5)
    if dup > rules["max_duplicate_fraction"]:
        r.errors.append(f"duplicados: {dup:.3%} > {rules['max_duplicate_fraction']:.3%}")
    return r


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_dataset(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path)


def write_manifest(manifest_path: str | Path, csv_path: str | Path, report: ValidationReport) -> dict:
    """Manifiesto versionado en Git (puntero al dato, estilo DVC): el CSV no entra al repo, su hash sí."""
    m = {"file": str(csv_path), "sha256": sha256_file(csv_path), "validation": report.to_dict()}
    Path(manifest_path).parent.mkdir(parents=True, exist_ok=True)
    Path(manifest_path).write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    return m
