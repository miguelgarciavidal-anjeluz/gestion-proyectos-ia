# Cambiós respecto proyecto fase 2.

Originales intactos en [Proyecto](https://github.com/miguelgarciavidal-anjeluz/gestion-proyectos-ia/tree/main/Proyecto) de la fase2. Lo que se conservó: el Pipeline sklearn (StandardScaler + OneHot + `RandomForest(300, random_state=42)`),
la partición 80/20 + 1/3 de validación, la regla de `find_best_threshold` (mínimos F1 0.90 / Precisión 0.89, fallback 0.5), las métricas
(Accuracy, Precision, Recall, F1, ROC_AUC, Specificity, CV 5-fold, IC95 % del recall), la interfaz `POST /predict` con parámetros de query
y los nombres de campos (incluida `incorparation_days`).

## Hallazgos revisados que cambian el comportamiento

| # | Hallazgo en tus archivos | Qué hace ahora |
|---|---|---|
| 1 | **El umbral entrenado nunca se usa en producción**: el `.pkl` guarda sólo el Pipeline y `service.py` llama `model.predict` (corte 0.5), aunque la documentación fija 0.37 | El artefacto es un *bundle* `{pipeline, threshold, features, api_fields}`; la API aplica `predict_proba >= umbral`. Prueba de regresión: `test_threshold_is_applied_not_0_5` |
| 2 | La respuesta era `0/1` (int) o `None`; la documentación dice `{"fraud": true}` | `true/false` o `null` |
| 3 | `initial_balance` y `client_income` negativos llegaban al modelo (sólo se validaban tx, histórico e incorporación) | Negativos y no finitos → `{"fraud": null}`. Las reglas originales (`> 0`) se mantienen; `0` sigue permitido en saldo e ingreso |
| 4 | Sin cotas superiores: tus casos con `9999999999999.99` o `999999999999999` días sí se predicen | Se conserva (caso `ok` en el contrato); pendiente decidir cotas de plausibilidad |
| 5 | El split de validación (1/3) no estaba estratificado | Estratificado (`stratify_validation` en `params.yaml`); los números pueden variar frente a tu corrida original |
| 6 | Recall se calculaba con `cross_validate` y otra vez con `cross_val_score` (5 entrenamientos de más); se redondeaba la media a 2 decimales antes del IC | Una sola pasada (`recall_bin`), sin redondeo previo |
| 7 | Todo el código corría a nivel de módulo, sin `if __name__ == "__main__"`; rutas `../data`, `../models` | Código en paquete `pld`, ejecución por CLI; rutas en `params.yaml`. (En macOS el multiprocesamiento usa *spawn*: los scripts sin guard re-ejecutan el módulo) |
| 8 | `target='diabetes_target'` y `models_list` por defecto son restos de una plantilla; `from sklearn.metrics import *` | Eliminados / imports explícitos |
| 9 | `python-multipart` en requirements no se usa (la API no recibe formularios) | Se quitó; se explicita `joblib` (usado para guardar/cargar) |
| 10 | El modelo entrenaba con **todas** las columnas del CSV salvo el target, pero la API sólo envía 5 | Se entrena con las 5 de `params.yaml`; si el CSV trae más, el pipeline avisa (*warning*). **Confirma que el CSV real sólo tiene esas 5 + IS_FRAUD** |
| 11 | RF sin `n_jobs` (un solo núcleo) | `n_jobs=-1` (aprovecha el M4); con `random_state` fijo el resultado no cambia |

## Archivos
- `randomForestModelAML.py` → `src/pld/model.py` (mismas clases `ModelEvaluator`, `PLDEvaluatorModels`) + `src/pld/pipeline.py` (orquestación, gate, registro).
- `service.py` → `src/pld/service.py` (lógica) + `src/pld/api.py` (FastAPI; añade `/health` y `/version`, conserva `GET /`).
- `simuladorClienteAPI.py`, `simuladorMasivo.py`, `simular.py` → `tools/` (URL configurable; los 31 casos de `simuladorMasivo` están en `tools/casos_masivo.py` con resultado esperado y son además pruebas automatizadas; `simular.py` aplica el umbral).
