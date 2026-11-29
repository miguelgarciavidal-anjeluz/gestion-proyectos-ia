# Pipeline MLOps + GitOps — Detección de operaciones fraudulentas PLD v2

Alumno: Miguel Ángel García Vidal · Construido sobre `randomForestModelAML.py`, `service.py`, `simular*.py` y `requirements.txt`; cambios explicados en `docs/CAMBIOS_SOBRE_FASE2.md`).

```mermaid
flowchart TD
  A[git push / PR] --> B[CI: ruff + 40 pruebas<br/>código · datos · modelo · contrato 31 casos · GitOps]
  B --> C[Pipeline ML: validar datos → ModelEvaluator RF v3<br/>→ umbral → quality gate → registro versionado]
  C -->|gate rechaza| X[❌ exit 20 · modelo 'rejected']
  C -->|aprueba| D[Docker con el MISMO modelo · smoke test<br/>versión + contrato + latencia p95]
  D --> E[Deploy-local → contenedor local]
  D --> F[AWS: ECR → PR a release.yaml → reconciliador → App Runner]
```

## Ejecutar

```bash
brew install python@3.13          # una vez (y Docker Desktop si quieres contenedor)
make setup                        # crea .venv e instala dependencias (scripts/setup_mac.sh)
make test                         # 40 pruebas
make pipeline                     # dataset SINTÉTICO -> entrena -> gate -> registro -> models/current/
#   con tu dataset real:  cp ../data/archive/resultados.csv data/raw/ && make pipeline-real
make api                          # API en http://127.0.0.1:8000  (docs en /docs)
make simulate                     # en otra terminal: tus 31 casos de simuladorMasivo.py contra la API
make deploy-local                 # (Docker) imagen + GitOps sobre un contenedor en http://127.0.0.1:8001
make evidence                     # regenera evidence/ (incluye lo que aquí no pude ejecutar)
```
Notas: la imagen se construye nativa Apple M4 `arm64`; para AWS App Runner (x86_64) usa `make docker-build-amd64`
(en CI ya se construye `linux/amd64`). Los scripts usan sólo `sh`/Python y `make` 3.81 (el de Xcode CLT).

## Evidencia
- make test
  ![make test](evidence/console/make_test01.png)

  ![make test2](evidence/console/make_test02.png)

- make pipeline-real
  ![make pipeline](evidence/console/make_pipeline.png)
- make api
  ![make api](evidence/console/make_api.png)
- make simulate
  ![make simulate](evidence/console/make_simulate.png)
- make deploy-local
  ![make deploy-local](evidence/console/make_deploy-local01.png)
  ![make deploy-local](evidence/console/make_deploy-local02.png)
  ![make deploy-local](evidence/console/make_deploy-local03.png)
- make evidence
![make deploy-local](evidence/console/make_evidence.png)
## Dónde está cada requisito

| Requisito | Dónde |
|---|---|
| Integración continua | `.github/workflows/ci.yml` (lint, pruebas, pipeline ML, build+smoke+Trivy) |
| Pruebas de código y datos | `tests/` (40) · `src/pld/data.py::validate_dataframe` (bloqueante) · contrato de los 31 casos de `simuladorMasivo.py` |
| Versionado de modelos/artefactos | `src/pld/registry.py` (SHA-256, git SHA, hash de datos y params) · `data/data.manifest.json` · tag de imagen `versión-sha` |
| Despliegue continuo / GitOps | `deploy/environments/{local,staging,production}/release.yaml` · `src/pld/gitops.py` · `gitops-reconcile.yml` · `scripts/deploy_local.py` |
| Decisiones justificadas | `docs/DECISIONES_TECNICAS.md` |
| Evidencias | `docs/EVIDENCIAS.md`, `evidence/` |

## Reportes

La documentación del proyecto se encuentra en `docs/reportes`. Esta documentación abarca:

- [Documento Técnico de Operación](docs/Reportes/Documento_Técnico_Operación.docx).
- [Portafolio Técnico Estratégico.](docs/Reportes/Portfolio_técnico_estratégico.pptx)
- [Presentación a Stakeholders.](docs/Reportes/Portfolio_técnico_estratégico.mp4)

## Importante
- Sin un `resultados.csv` el pipeline usa datos **sintéticos** (`--synthetic`).
- Los umbrales del quality gate (`params.yaml`) son una propuesta; deben aprobarse con Riesgos.
- Reemplaza `111122223333` en `staging|production/release.yaml` y configura los secrets/variables de AWS para el flujo en la nube.
