# Compatible con GNU Make 3.81 (el de macOS / Xcode Command Line Tools).
PY ?= .venv/bin/python
export PYTHONPATH := src:tests:tools
DATA ?= data/raw/resultados.csv

.PHONY: setup test lint pipeline pipeline-real api simulate docker-build docker-build-amd64 deploy-local smoke evidence clean
setup:
	sh scripts/setup_mac.sh
test:
	$(PY) -m pytest -v
lint:
	$(PY) -m ruff check src tests tools scripts
# Con el dataset real: copia resultados.csv a data/raw/ (o usa: make pipeline-real DATA=ruta/resultados.csv)
pipeline-real:
	$(PY) -m pld.pipeline --data $(DATA)
# Sin dataset: genera uno SINTÉTICO con el mismo esquema (demostración / CI)
pipeline:
	$(PY) -m pld.pipeline --synthetic
api:
	MODEL_PATH=models/current/model.pkl $(PY) -m uvicorn pld.api:create_app --factory --host 127.0.0.1 --port 8000
simulate:
	$(PY) tools/simuladorMasivo.py --repeat 200
docker-build:
	docker build -t pld-fraud-detector:local .
docker-build-amd64:
	docker buildx build --platform linux/amd64 -t pld-fraud-detector:local-amd64 --load .
deploy-local:
	$(PY) scripts/deploy_local.py
smoke:
	$(PY) scripts/smoke_test.py http://127.0.0.1:8001
evidence:
	$(PY) scripts/collect_evidence.py
clean:
	rm -rf .sim reports models/registry models/current data/raw .pytest_cache .ruff_cache
