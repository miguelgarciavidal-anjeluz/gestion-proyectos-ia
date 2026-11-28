#!/usr/bin/env python3
"""Smoke test post-despliegue: /health, /version, /predict (query params) y latencia p95 (SLA).
Uso: smoke_test.py http://127.0.0.1:8001 [--expect-version 3.1] [--p95-ms 250]"""
import argparse
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request

SAMPLE = {"initial_balance": 3167.92, "tx_amount": 3167.92, "historical_amount": 3801.5,
          "client_income": 15839.6, "incorparation_days": 1852}


def call(url, method="GET"):
    req = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("--expect-version")
ap.add_argument("--retries", type=int, default=30)
ap.add_argument("--p95-ms", type=float, default=250)
ap.add_argument("--n", type=int, default=50)
a = ap.parse_args()
for _ in range(a.retries):
    try:
        assert call(a.base + "/health")["status"] == "ok"
        break
    except Exception:
        time.sleep(2)
else:
    sys.exit("FAIL: /health no respondió")
ver = call(a.base + "/version")
url = a.base + "/predict?" + urllib.parse.urlencode(SAMPLE)
pred, lat = call(url, "POST"), []
assert set(pred) == {"fraud"} and isinstance(pred["fraud"], bool), pred
for _ in range(a.n):
    t = time.perf_counter()
    call(url, "POST")
    lat.append((time.perf_counter() - t) * 1000)
p95 = statistics.quantiles(lat, n=20)[-1]
if a.expect_version and str(ver["model_version"]) != a.expect_version:
    sys.exit(f"FAIL: versión {ver['model_version']} != esperada {a.expect_version}")
if p95 > a.p95_ms:
    sys.exit(f"FAIL: latencia p95 {p95:.0f} ms > SLA {a.p95_ms:.0f} ms")
print("SMOKE OK", json.dumps({"version": ver, "predict": pred, "p95_ms": round(p95, 1)}))
