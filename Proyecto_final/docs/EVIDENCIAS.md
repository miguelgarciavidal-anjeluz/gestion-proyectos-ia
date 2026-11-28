# Evidencias

Entorno de generación: **sandbox Linux x86_64, 1 núcleo, Python 3.12, datos sintéticos** (no pude ejecutar en tu M4 ni con Docker/AWS).
Regenera en tu Mac con `make evidence` (el script es portable y añade lo omitido aquí).

| Ejecutado y evidenciado aquí | NO ejecutado aquí |
|---|---|
| 37 de 40 pruebas; pipeline completo; gate; registro e integridad; reconciliación GitOps simulada; contrato de los 31 casos a nivel servicio | 3 pruebas HTTP de FastAPI y el contrato HTTP (falta `fastapi` en el sandbox); `make deploy-local` y `DockerBackend` contra Docker real (sólo probado con un Docker simulado); GitHub Actions/AWS; `ruff` |

- **E1 `01_tests.log`** — `Ran 40 tests … OK (skipped=3)`.
- **E2 `02_pipeline_success.log`** — 51 000 filas sintéticas → RF(300) → umbral **0.52** (regla de tu `find_best_threshold`) → test: Precision 0.966, Recall 0.914, F1 0.940, FPR 0.0065, ROC-AUC 0.974; CV(5) ROC-AUC 0.975±0.003; IC95 % recall (0.9136, 0.9303). Gate 5/5 → v3.1 `approved` → staging → exportado.
- **E3 `03_data_failure.log`** — nulos en `CLIENT_INCOMES` → exit 10; y, por separado, montos negativos en `TX_AMOUNT` → exit 10; 0 versiones registradas.
- **E4 `04_gate_failure.log`** — con precisión mínima 0.999: `FAIL precision=0.9616` → `rejected`, exit 20, no se crea `models/current`.
- **E5 `05_registry.log`** — hashes, git SHA, integridad OK; alterar 1 byte del `.pkl` → `verify=False` y exportación bloqueada.
- **E6 `06_inference_contract.log`** — umbral 0.52 aplicado; los 31 casos de `simuladorMasivo.py`: **0/31 fuera de contrato** (ok / `null` / error de tipo).
- **E7 `07_gitops.log`** — drift inicial (exit 2) → bump del `release.yaml` → aplicación → idempotencia → cambio manual detectado (exit 2) → self-healing → rollback.
- **E8 `08_git_history.log`** — commits y SHA-256 de artefactos.

Para completar en tu Mac: salida de `make test` (con las 3 pruebas HTTP), `make deploy-local` (imagen, reconciliación, `SMOKE OK` con p95), `make simulate`, y —con tu `resultados.csv`— `make pipeline-real`.
