"""Registro local de modelos versionados, inmutables y con integridad verificable (SHA-256)."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

STAGES = ("staging", "production")

def git_sha() -> str:
    if os.getenv("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:7]
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "nogit"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def params_hash(params: dict) -> str:
    return sha256_bytes(json.dumps(params, sort_keys=True).encode())


class RegistryError(Exception):
    pass


class Registry:
    def __init__(self, root: str | Path, major: int):
        self.root, self.major = Path(root), major
        (self.root / "versions").mkdir(parents=True, exist_ok=True)

    # ---- lectura ----
    def versions(self) -> list[str]:
        vs = [p.name for p in (self.root / "versions").iterdir() if p.is_dir()]
        return sorted(vs, key=lambda v: tuple(int(x) for x in v.split(".")))

    def meta(self, version: str) -> dict:
        return json.loads((self.root / "versions" / version / "metadata.json").read_text())

    def stages(self) -> dict:
        f = self.root / "stages.json"
        return json.loads(f.read_text()) if f.exists() else {s: None for s in STAGES}

    def verify(self, version: str) -> bool:
        """True si el artefacto en disco coincide con el hash registrado (detecta manipulación)."""
        art = self.root / "versions" / version / "model.pkl"
        return art.exists() and sha256_bytes(art.read_bytes()) == self.meta(version)["model_sha256"]

    def load(self, version: str) -> dict:
        if not self.verify(version):
            raise RegistryError(f"integridad fallida para {version}")
        return joblib.load(self.root / "versions" / version / "model.pkl")

    # ---- escritura ----
    def register(self, bundle: dict, metrics: dict, gate: dict, params: dict, data_sha256: str) -> str:
        vs = self.versions()
        nxt = (max(int(v.split(".")[1]) for v in vs) + 1) if vs else 1
        version = f"{self.major}.{nxt}"
        d = self.root / "versions" / version
        d.mkdir(parents=True)
        joblib.dump(bundle, d / "model.pkl")
        meta = {
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_sha": git_sha(),
            "data_sha256": data_sha256,
            "params_sha256": params_hash(params),
            "model_sha256": sha256_bytes((d / "model.pkl").read_bytes()),
            "threshold": bundle["threshold"],
            "features": bundle["features"],
            "metrics": metrics,
            "gate": gate,
            "status": "approved" if gate["passed"] else "rejected",
            "libs": {"python": platform.python_version(), "scikit-learn": sklearn.__version__,
                     "numpy": np.__version__, "pandas": pd.__version__},
        }
        (d / "metadata.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        return version

    def promote(self, version: str, stage: str) -> None:
        if stage not in STAGES:
            raise RegistryError(f"stage inválido: {stage}")
        m = self.meta(version)
        if m["status"] != "approved":
            raise RegistryError(f"{version} no pasó el quality gate; no se puede promover")
        if not self.verify(version):
            raise RegistryError(f"{version} falló verificación de integridad")
        st = self.stages()
        if stage == "production" and st.get("staging") != version:
            raise RegistryError("a producción sólo se promueve lo que está actualmente en staging")
        st[stage] = version
        (self.root / "stages.json").write_text(json.dumps(st, indent=2) + "\n")

    def export(self, stage: str, dest: str | Path) -> Path:
        """Copia el modelo del stage a models/current/ (lo que se hornea en la imagen Docker)."""
        version = self.stages().get(stage)
        if not version:
            raise RegistryError(f"no hay modelo en {stage}")
        if not self.verify(version):
            raise RegistryError(f"{version} falló verificación de integridad")
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        src = self.root / "versions" / version
        shutil.copy2(src / "model.pkl", dest / "model.pkl")
        shutil.copy2(src / "metadata.json", dest / "metadata.json")
        return dest / "model.pkl"
