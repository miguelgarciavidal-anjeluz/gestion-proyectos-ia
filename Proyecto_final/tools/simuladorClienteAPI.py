"""Cliente interactivo (original simuladorClienteAPI.py). Cambio: URL configurable con --url / PLD_URL."""
import argparse
import os

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--url", default=os.getenv("PLD_URL", "http://127.0.0.1:8000"))
a = ap.parse_args()

params = {
    "initial_balance": float(input("Initial Balance:")),
    "tx_amount": float(input("Tx Amount:")),
    "client_income": float(input("Client Income:")),
    "historical_amount": float(input("Historical Amount:")),
    "incorparation_days": float(input("Incorporation Days:")),
}
print(requests.post(a.url + "/predict", params=params, timeout=10).json())
