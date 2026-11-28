"""API REST. Mantiene la interfaz de service.py: POST /predict con parámetros de query y respuesta {"fraud": ...}."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI

from .service import PredictionService, check_payload

log = logging.getLogger("pld.api")


def create_app(model_path: str | None = None) -> FastAPI:
    # Falla rápido si el modelo no existe o está corrupto: el despliegue no queda "healthy" y se revierte.
    service = PredictionService.from_path(Path(model_path or os.getenv("MODEL_PATH", "models/current/model.pkl")))
    app = FastAPI(title="PLD Fraud Detector", version=str(service.metadata.get("version", "dev")))

    @app.get("/")
    def home():
        return {"mensaje": "API de modelo funcionando"}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/version")
    def version():
        m = service.metadata
        return {"model_version": m.get("version"), "git_sha": m.get("git_sha"),
                "model_sha256": m.get("model_sha256"), "threshold": service.threshold}

    @app.post("/predict")
    def predict(initial_balance: float, tx_amount: float, client_income: float, historical_amount: float,
                incorparation_days: float):
        payload = {"initial_balance": initial_balance, "tx_amount": tx_amount, "client_income": client_income,
                   "historical_amount": historical_amount, "incorparation_days": incorparation_days}
        reason = check_payload(payload, service.api_fields)
        if reason:
            log.warning("entrada rechazada: %s", reason)
            return {"fraud": None}
        return {"fraud": bool(service.predict(payload))}

    return app
