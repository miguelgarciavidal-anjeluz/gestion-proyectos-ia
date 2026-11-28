#!/usr/bin/env python3
"""Ejecuta el pipeline completo en entorno local/simulado y guarda las evidencias en evidence/.
Portable (macOS/Linux): sólo Python + git. Uso: python scripts/collect_evidence.py"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
ENV = {**os.environ, "PYTHONPATH": os.pathsep.join(["src", "tests", "tools"])}
E = Path("evidence")
E.mkdir(exist_ok=True)
for f in E.glob("*.log"):
    f.unlink()
shutil.rmtree(".sim", ignore_errors=True)


def run(args, out, title, header=True):
    r = subprocess.run([sys.executable, *args], capture_output=True, text=True, env=ENV)
    with open(E / out, "a") as fh:
        if header:
            fh.write(f"################ {title}\n")
        fh.write(r.stdout + r.stderr + f"exit={r.returncode}\n")
    print(f"[{r.returncode}] {out}")
    return r


def py(code, out, title=None):
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=ENV)
    with open(E / out, "a") as fh:
        if title:
            fh.write(f"\n---- {title}\n")
        fh.write(r.stdout + r.stderr)
    return r


# 01 pruebas
run(["-m", "unittest", "discover", "-s", "tests", "-v"], "01_tests.log",
    "01 PRUEBAS AUTOMATIZADAS (código, datos, modelo, registro, servicio, contrato de 31 casos, GitOps)")

# 02 pipeline exitoso (dataset SINTÉTICO si no existe data/raw/resultados.csv)
data = "data/raw/resultados.csv"
common = ["--registry", ".sim/ci/registry", "--export-dir", ".sim/ci/current", "--reports", ".sim/ci/reports",
          "--set", "data.manifest=.sim/ci/manifest.json"]
first = ["--data", data] if Path(data).exists() else ["--synthetic", "--data", ".sim/ci/resultados.csv"]
csv = data if Path(data).exists() else ".sim/ci/resultados.csv"
run(["-m", "pld.pipeline", *first, *common], "02_pipeline_success.log",
    "02 PIPELINE EXITOSO (datos -> validación -> entrenamiento -> gate -> registro -> promoción)")
if Path(".sim/ci/reports/pipeline_report.json").exists():
    shutil.copy(".sim/ci/reports/pipeline_report.json", E / "pipeline_report_success.json")

# 03 fallo de datos
import pandas as pd  # noqa: E402
df = pd.read_csv(csv)
df.loc[:50, "CLIENT_INCOMES"] = None
df.loc[100:130, "TX_AMOUNT"] = -10
Path(".sim/bad").mkdir(parents=True, exist_ok=True)
df.to_csv(".sim/bad/corrupto.csv", index=False)
run(["-m", "pld.pipeline", "--data", ".sim/bad/corrupto.csv", "--registry", ".sim/bad/registry", "--export-dir",
     ".sim/bad/current", "--reports", ".sim/bad/reports", "--set", "data.manifest=.sim/bad/m.json"],
    "03_data_failure.log", "03 FALLO DE DATOS (nulos + montos negativos) -> exit 10 esperado")
with open(E / "03_data_failure.log", "a") as fh:
    n = len(list(Path(".sim/bad/registry/versions").glob("*"))) if Path(".sim/bad/registry/versions").exists() else 0
    fh.write(f"versiones registradas: {n} (esperado 0)\n")
df = pd.read_csv(csv)
df.loc[100:130, "TX_AMOUNT"] = -10
df.to_csv(".sim/bad/corrupto2.csv", index=False)
run(["-m", "pld.pipeline", "--data", ".sim/bad/corrupto2.csv", "--registry", ".sim/bad/registry", "--export-dir",
     ".sim/bad/current", "--reports", ".sim/bad/reports", "--set", "data.manifest=.sim/bad/m.json"],
    "03_data_failure.log", "03b SÓLO montos negativos -> exit 10 esperado")

# 04 fallo del gate
run(["-m", "pld.pipeline", "--data", csv, "--registry", ".sim/gate/registry", "--export-dir", ".sim/gate/current",
     "--reports", ".sim/gate/reports", "--set", "data.manifest=.sim/gate/m.json", "--set", "gate.min_precision=0.999",
     "--set", "model.n_estimators=40"], "04_gate_failure.log",
    "04 FALLO DEL GATE (precisión mínima 0.999) -> modelo 'rejected', sin promover, exit 20 esperado")
with open(E / "04_gate_failure.log", "a") as fh:
    fh.write(f"models/current creado: {'SI' if Path('.sim/gate/current').exists() else 'NO'} (esperado NO)\n")

# 05 registro, integridad y manipulación
py('''
import shutil
from pathlib import Path
from pld.registry import Registry
for name, root in [("ejecución CI", ".sim/ci/registry"), ("ejecución con gate rechazado", ".sim/gate/registry")]:
    r = Registry(root, 3); print("==", name, "| stages:", r.stages())
    for v in r.versions():
        m = r.meta(v); x = m["metrics"]
        print(f" v{v} status={m['status']:<9} git={m['git_sha']} umbral={m['threshold']} precision={x['Precision']:.3f} "
              f"recall={x['Recall']:.3f} fpr={x['FPR']:.3f} sha256={m['model_sha256'][:12]} integridad={'OK' if r.verify(v) else 'FALLA'}")
        fails = [c['metric'] for c in m['gate']['checks'] if not c['ok']]
        if fails: print("   checks que fallaron:", fails)
print("== Prueba de manipulación")
shutil.rmtree(".sim/tamper", ignore_errors=True); shutil.copytree(".sim/ci/registry", ".sim/tamper")
r = Registry(".sim/tamper", 3); v = r.versions()[-1]
print("antes: verify =", r.verify(v))
art = Path(".sim/tamper/versions")/v/"model.pkl"; art.write_bytes(art.read_bytes()+b"\\x00")
print("tras alterar 1 byte: verify =", r.verify(v))
try: r.export("staging", ".sim/tamper/out")
except Exception as e: print("export bloqueado ->", type(e).__name__, e)
Path("evidence/registry_metadata").mkdir(exist_ok=True)
for ver in Registry(".sim/ci/registry",3).versions(): shutil.copy(f".sim/ci/registry/versions/{ver}/metadata.json", f"evidence/registry_metadata/v{ver}.json")
''', "05_registry.log", None)

# 06 inferencia + contrato de los 31 casos de simuladorMasivo.py
py('''
from pld.service import PredictionService
from casos_masivo import CASES
s = PredictionService.from_path(".sim/ci/current/model.pkl")
print("modelo:", s.metadata["version"], "| umbral aplicado:", s.threshold, "| git:", s.metadata["git_sha"])
print("\\nCasos de simuladorMasivo.py (service-level):")
bad = 0
for i, (p, exp) in enumerate(CASES):
    try:
        got = s.predict(p); kind = "none" if got is None else "ok"
    except TypeError: got, kind = "TypeError", "type_error"
    bad += kind != exp
    print(f" {i:2d} esperado={exp:<10} obtenido={kind:<10} fraud={got}")
print(f"fuera de contrato: {bad}/{len(CASES)}")
try:
    from fastapi.testclient import TestClient
    from pld.api import create_app
    c = TestClient(create_app(".sim/ci/current/model.pkl"))
    print("\\nAPI HTTP:", c.get("/").json(), c.get("/version").json())
    print("POST /predict ->", c.post("/predict", params=CASES[0][0]).json())
except ImportError:
    print("\\nAPI HTTP: OMITIDO (fastapi no instalado en este entorno; en tu Mac se ejecuta con make test / make deploy-local)")
''', "06_inference_contract.log", None)
with open(E / "06_inference_contract.log", "a") as fh:
    fh.write("")

# 07 GitOps simulado
rel = "deploy/environments/staging/release.yaml"
orig = Path(rel).read_text()
Path(".sim").mkdir(exist_ok=True)
rep = json.loads(Path(".sim/ci/reports/pipeline_report.json").read_text()) if Path(".sim/ci/reports/pipeline_report.json").exists() else {}
ver = rep.get("version", "3.1")
sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "nogit"
tag = f"{ver}-{sha}"
g = ["-m", "pld.gitops"]
log = "07_gitops.log"
def step(t): open(E / log, "a").write(f"\n--- {t}\n")
open(E / log, "w").write("################ 07 GITOPS (nube simulada)\n")
step("1) nube vacía: dry-run detecta drift (exit 2)"); run([*g, "reconcile", "--release", rel, "--dry-run"], log, "", False)
step(f"2) el CD cambia el estado deseado en Git (bump a {tag})"); run([*g, "bump", "--release", rel, "--tag", tag, "--model-version", ver], log, "", False)
open(E / log, "a").write(subprocess.run(["git", "diff", "-U0", "--", rel], capture_output=True, text=True).stdout)
step("3) merge del PR => el reconciliador aplica"); run([*g, "reconcile", "--release", rel], log, "", False)
step("4) segunda ejecución: idempotente (sin drift)"); run([*g, "reconcile", "--release", rel, "--dry-run"], log, "", False)
state = Path(".sim/cloud_state.json"); s = json.loads(state.read_text()); s["pld-fraud-detector-staging"]["image"] = "evil/image:latest"; state.write_text(json.dumps(s))
step("5) alguien cambia la imagen a mano (drift) -> exit 2"); run([*g, "reconcile", "--release", rel, "--dry-run"], log, "", False)
step("6) reconciliación periódica corrige (self-healing)"); run([*g, "reconcile", "--release", rel], log, "", False)
Path(rel).write_text(orig)
step("7) rollback = revertir release.yaml en Git"); run([*g, "reconcile", "--release", rel], log, "", False)

# 08 historial git + hashes
with open(E / "08_git_history.log", "w") as fh:
    fh.write(subprocess.run(["git", "log", "--format=%h %ad %s", "--date=short"], capture_output=True, text=True).stdout)
    import hashlib
    fh.write("\nSHA-256 de artefactos:\n")
    for f in [*sorted(Path(".sim/ci/current").glob("*")), Path("params.yaml"), Path("Dockerfile"), Path("requirements.txt")]:
        fh.write(f"  {hashlib.sha256(f.read_bytes()).hexdigest()[:16]} {f}\n")
print("Evidencias en evidence/")
