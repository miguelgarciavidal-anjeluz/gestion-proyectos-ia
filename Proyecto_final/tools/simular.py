"""Predicción por lotes con el artefacto del modelo (original simular.py). Cambio: carga el bundle del pipeline
(modelo + umbral) y aplica el umbral; el original usaba model.predict (umbral 0.5 implícito)."""
import argparse

import joblib
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="models/current/model.pkl")
a = ap.parse_args()
bundle = joblib.load(a.model)

cols = ["INIT_BALANCE", "TX_AMOUNT", "CLIENT_INCOMES", "HIST_AMOUNT", "INCORPORATION"]
tx = pd.DataFrame([[6335.83, 3167.92, 23976047.89, 6335.84, 2402.0],
                   [17727.18, 1181.75, 51111005.38, 5908.75, 385.0],
                   [3545.44, 1181.75, 4855550.99, 1181.75, 752.0]], columns=cols)
print(tx)
proba = bundle["pipeline"].predict_proba(tx[bundle["features"]])[:, 1]
for i, p in enumerate(proba):
    print(f"Transacción {i + 1} es fraude: {'Positivo' if p >= bundle['threshold'] else 'Negative'} "
          f"(p={p:.3f}, umbral={bundle['threshold']})")
