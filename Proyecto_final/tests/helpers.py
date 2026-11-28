from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def params():
    p = yaml.safe_load((ROOT / "params.yaml").read_text())
    p["model"]["n_estimators"] = 25            # rápido en tests
    p["training"]["cv_folds"] = 3
    p["data"]["validation"]["min_rows"] = 500
    return p


def small_df(p, n=4000):
    from pld.data import generate_synthetic
    d = p["data"]
    return generate_synthetic(n, p["seed"], d["features"], d["target"])


class StubPipeline:
    """Pipeline falso: siempre p=0.5 (para probar que se aplica el umbral)."""
    def predict_proba(self, X):
        import numpy as np
        return np.tile([0.5, 0.5], (len(X), 1))


def stub_bundle(threshold, p=None):
    p = p or params()
    return {"pipeline": StubPipeline(), "threshold": threshold, "features": p["data"]["features"],
            "api_fields": p["data"]["api_fields"], "name": "stub"}
