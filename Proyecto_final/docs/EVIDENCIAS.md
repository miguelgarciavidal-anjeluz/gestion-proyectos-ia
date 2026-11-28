# Evidencias

Entorno de generación: **Mac M4, Python 3.12, datos originales; ejecución Docker** (no se pudo ejecutar en Docker/AWS).

| Ejecutado y evidenciado aquí | NO ejecutado aquí |
|---|---|
| 37 de 40 pruebas; pipeline completo; gate; registro e integridad; reconciliación GitOps simulada; contrato de los 31 casos a nivel servicio | GitHub Actions/AWS; `ruff` |

- **E1 `01_tests.log`** — `Ran 40 tests … OK (skipped=3)`.
- **E2 `02_pipeline_success.log`** — 51 367 filas; 51 000 si se generan (sintéticas) → RF(300) → umbral **0.44** (regla de `find_best_threshold`) → test: Precision 0.985, Recall 0.979, F1 0.982, FPR 0.0038, ROC-AUC 0.999; CV(5) ROC-AUC 0.975±0.003; IC95 % recall (0.9136, 0.9303). Gate 5/5 → v3.1 `approved` → staging → exportado.
- **E3 `03_data_failure.log`** — nulos en `CLIENT_INCOMES` → exit 10; y, por separado, montos negativos en `TX_AMOUNT` → exit 10; 0 versiones registradas.
- **E4 `04_gate_failure.log`** — con precisión mínima 0.999: `FAIL precision=0.9616` → `rejected`, exit 20, no se crea `models/current`.
- **E5 `05_registry.log`** — hashes, git SHA, integridad OK; alterar 1 byte del `.pkl` → `verify=False` y exportación bloqueada.
- **E6 `06_inference_contract.log`** — umbral 0.44 aplicado; los 31 casos de `simuladorMasivo.py`: **0/31 fuera de contrato** (ok / `null` / error de tipo).
- **E7 `07_gitops.log`** — drift inicial (exit 2) → bump del `release.yaml` → aplicación → idempotencia → cambio manual detectado (exit 2) → self-healing → rollback.
- **E8 `08_git_history.log`** — commits y SHA-256 de artefactos.
