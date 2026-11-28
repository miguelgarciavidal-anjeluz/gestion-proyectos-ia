"""Los 31 casos de simuladorMasivo.py con el resultado esperado (contrato de la API).

ok = devuelve True/False | none = {"fraud": null} | type_error = tipo inválido (FastAPI responde 422; sin clave 'fraud')
"""
B = {"initial_balance": 3167.92, "tx_amount": 3167.92, "historical_amount": 3801.5,
     "client_income": 15839.6, "incorparation_days": 1852}
N = {"initial_balance": 3545.44, "tx_amount": 1181.75, "historical_amount": 354.52,
     "client_income": 10636.32, "incorparation_days": 408}
M = {"initial_balance": 5800.0, "tx_amount": 1000, "historical_amount": 890, "client_income": 999,
     "incorparation_days": 890}
HUGE = 9999999999999.99


def _w(base, **kw):
    return {**base, **kw}


CASES = [
    (B, "ok"), (N, "ok"),
    (_w(M, historical_amount=798, client_income=0), "ok"),
    (_w(M, initial_balance=0.0, incorparation_days=1132), "ok"),
    (_w(N, tx_amount=0.0), "none"),
    (_w(M, historical_amount=0.0, incorparation_days=490), "none"),
    (_w(M, client_income=0.0), "ok"),
    (_w(M, incorparation_days=0), "none"),
    (_w(N, tx_amount=0.01), "ok"),
    (_w(N, initial_balance=HUGE), "ok"),
    (_w(N, tx_amount=HUGE), "ok"),
    (_w(N, initial_balance=999.99, historical_amount=HUGE), "ok"),
    (_w(N, tx_amount=0.01, client_income=HUGE), "ok"),
    (_w(N, incorparation_days=999999999999999), "ok"),
    (_w(N, incorparation_days=1), "ok"),
    (_w(B, initial_balance=-10000.0), "none"),
    (_w(B, tx_amount=-10000), "none"),
    (_w(B, historical_amount=-10000), "none"),
    (_w(N, client_income=-10000.0), "none"),
    (_w(B, incorparation_days=-10000), "none"),
    ({k: 0 for k in B}, "none"),
] + [(_w(B, **{k: "ABC"}), "type_error") for k in B] + [(_w(B, **{k: []}), "type_error") for k in B]
