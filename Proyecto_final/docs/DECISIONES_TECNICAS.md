# Decisiones técnicas (ADR)

| # | Decisión | Alternativas | Justificación | Evidencia |
|---|---|---|---|---|
| 001 | **Reutilizar tus clases** (`ModelEvaluator`, `PLDEvaluatorModels`) dentro de un paquete con `params.yaml` y CLI | Reescribir el entrenamiento; notebooks | Se conserva el modelo y la regla de umbral que ya documentaste; el cambio de cualquier hiperparámetro es un diff revisable en PR | `docs/CAMBIOS_SOBRE_TUS_ARCHIVOS.md` |
| 002 | **GitHub Actions** (CI) con OIDC hacia AWS | Jenkins, GitLab CI | El repo ya está en GitHub; sin servidor propio ni llaves de larga duración | `.github/workflows/` |
| 003 | **Pruebas en 4 capas**: datos, modelo, servicio/contrato, GitOps; los 31 casos de `simuladorMasivo.py` son pruebas de contrato | Sólo pruebas unitarias | El riesgo está en datos y modelo; el contrato real de la API ya estaba descrito por tus simuladores | `01_tests.log`, `06_inference_contract.log` |
| 004 | **Validación de datos bloqueante** antes de entrenar (esquema, tipos, nulos, rangos, etiqueta, balance, duplicados, volumen) | Confiar en la limpieza manual del notebook | Un dato corrupto no llega a producir un modelo | `03_data_failure.log` |
| 005 | **Versionado de datos con manifiesto SHA-256 en Git** (el CSV no entra al repo) | DVC + S3, Git LFS | Un dataset académico sin remoto; da trazabilidad dato→modelo sin infraestructura. Evolución: DVC | `data/data.manifest.json` |
| 006 | **Registro de modelos propio**: versión inmutable `3.N`, SHA-256, git SHA, hash de params/datos, versiones de librerías, etapas staging→production | MLflow | Un modelo, sin servidor de tracking; cubre inmutabilidad, integridad y linaje; migrable a MLflow | `05_registry.log` |
| 007 | **El umbral viaja dentro del artefacto** (bundle) y la API lo aplica | Pickle sólo con el Pipeline (original) | Corrige que se ignorara el umbral entrenado; garantiza que lo evaluado es lo servido | `test_threshold_is_applied_not_0_5` |
| 008 | **Quality gate bloqueante sobre el set de test** (precisión, recall, F1, FPR, % alertas); FNR 1 % sólo informativo | Gate con las metas FP 2 % / FN 1 % de la documentación | La documentación las declara hipótesis sin denominadores. Valores actuales = propuesta a aprobar por Riesgos | `02`, `04_gate_failure.log` |
| 009 | **Los modelos rechazados se registran** (`rejected`) y no se promueven ni exportan | Descartarlos | Auditoría de qué se probó y por qué se bloqueó | `04`, `05_registry.log` |
| 010 | **Mismo `requirements.txt` pinneado** para entrenar y servir; modelo horneado en la imagen; la API falla al arrancar si el modelo falta | Descargar el modelo al iniciar; versiones libres | Un pickle de sklearn sólo es fiable con la misma versión | `Dockerfile` |
| 011 | **Imagen**: no root, `HEALTHCHECK`, smoke test (versión, contrato, **latencia p95 ≤ 250 ms**) y Trivy | Sin escaneo/SLA | Cubre el SLA que la documentación lista como go/no-go | `scripts/smoke_test.py` |
| 012 | **Mac M4**: imagen local `arm64`; para AWS `linux/amd64` (App Runner es x86_64) | Una sola imagen | Evita el error de arquitectura al desplegar lo construido en el Mac | `Makefile`, `ci.yml` |
| 013 | **GitOps**: estado deseado en `deploy/environments/<env>/release.yaml`; el CD sólo abre PR; un reconciliador aplica y corrige *drift* (merge y cron 30 min) | `update-service` directo desde el CI | Git es la única fuente de verdad: auditoría, revisión, rollback con `git revert` | `07_gitops.log` |
| 014 | **Tres backends del reconciliador**: simulado (pruebas), **Docker local (tu Mac)** y App Runner | Sólo AWS | Permite demostrar el despliegue continuo completo sin cuenta de nube | `tests/test_gitops.py`, `scripts/deploy_local.py` |
| 015 | **Producción con aprobación manual** (`environment: production`) | Automático | La documentación (10.2) asigna a Riesgos la autorización de cambios | `gitops-reconcile.yml` |

## Brechas abiertas
Autenticación, calibración de probabilidades, SHAP/LIME, validación independiente, monitoreo de drift de datos en producción y cotas de plausibilidad
de las entradas siguen pendientes.
