#!/usr/bin/env python3
"""Despliegue continuo LOCAL (Docker Desktop en tu Mac), con el mismo flujo GitOps que producción:
  1) construye la imagen con el modelo exportado por el pipeline  2) cambia el estado deseado (release.yaml)
  3) el reconciliador lo aplica sobre Docker  4) smoke test (versión, contrato, latencia).
Después puedes `git commit` el release.yaml: el historial de Git es el historial de despliegues."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REL = "deploy/environments/local/release.yaml"


def sh(*cmd):
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


meta = json.loads((ROOT / "models/current/metadata.json").read_text())
version, sha = meta["version"], meta["git_sha"]
tag = f"{version}-{sha}"
sh("docker", "build", "-t", f"pld-fraud-detector:{tag}", ".")
sh(sys.executable, "-m", "pld.gitops", "bump", "--release", REL, "--tag", tag, "--model-version", version)
sh(sys.executable, "-m", "pld.gitops", "reconcile", "--backend", "docker", "--release", REL)
sh(sys.executable, "scripts/smoke_test.py", "http://127.0.0.1:8001", "--expect-version", version)
print(f"Desplegado modelo {version} en http://127.0.0.1:8001  (docs: /docs)")
