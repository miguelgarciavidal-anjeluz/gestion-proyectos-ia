"""Simulador masivo (original simuladorMasivo.py). Cambios: URL configurable, casos en casos_masivo.py con
resultado esperado (se comparan y el script falla si el contrato se rompe), acumulación en listas (no pd.concat
en bucle) y número de repeticiones configurable (--repeat, antes 1000 fijo)."""
import argparse
import os
import sys

import pandas as pd
import requests

from casos_masivo import CASES

ap = argparse.ArgumentParser()
ap.add_argument("--url", default=os.getenv("PLD_URL", "http://127.0.0.1:8000"))
ap.add_argument("--repeat", type=int, default=1000)
a = ap.parse_args()
url = a.url + "/predict"

rows, bad = [], 0
for payload, expected in CASES:
    got = requests.post(url, params=payload, timeout=10).json().get("fraud", "<422>")
    kind = "none" if got is None else "type_error" if got == "<422>" else "ok" if isinstance(got, bool) else "?"
    bad += kind != expected
    rows.append({**payload, "FRAUD": got, "esperado": expected, "ok": kind == expected})
print(pd.DataFrame(rows).to_string())
print(f"\ncasos fuera de contrato: {bad}/{len(CASES)}")

p = CASES[0][0]
res = [requests.post(url, params=p, timeout=10).json().get("fraud") for _ in range(a.repeat)]
print(pd.Series(res, name="Response").describe())
sys.exit(1 if bad else 0)
