"""Pruebas de inferencia y de contrato de la API (incluye los 31 casos de simuladorMasivo.py)."""
import tempfile
import unittest
from pathlib import Path

import joblib

from casos_masivo import CASES
from helpers import params, small_df, stub_bundle
from pld.model import train_model
from pld.service import PredictionService, check_payload

OK = {"initial_balance": 3167.92, "tx_amount": 3167.92, "historical_amount": 3801.5,
      "client_income": 15839.6, "incorparation_days": 1852}


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = params()
        cls.res = train_model(small_df(cls.p, 3000), cls.p)
        cls.svc = PredictionService(cls.res.bundle, {"version": "t"})

    def test_predict_returns_bool(self):
        self.assertIsInstance(self.svc.predict(OK), bool)

    def test_threshold_is_applied_not_0_5(self):
        """Regresión: el service.py original usaba model.predict (0.5) e ignoraba el umbral entrenado."""
        p = params()
        self.assertTrue(PredictionService(stub_bundle(0.37, p)).predict(OK))     # p=0.5 >= 0.37
        self.assertFalse(PredictionService(stub_bundle(0.60, p)).predict(OK))    # p=0.5 <  0.60

    def test_api_names_map_to_model_columns(self):
        df = self.svc._frame(OK)
        self.assertEqual(list(df.columns), ["INIT_BALANCE", "TX_AMOUNT", "CLIENT_INCOMES", "HIST_AMOUNT", "INCORPORATION"])
        self.assertEqual(df.iloc[0].tolist(), [3167.92, 3167.92, 15839.6, 3801.5, 1852])

    def test_masivo_contract_31_cases(self):
        """Cada caso de simuladorMasivo.py: ok -> bool | none -> None | type_error -> TypeError."""
        self.assertEqual(len(CASES), 31)
        for i, (payload, expected) in enumerate(CASES):
            with self.subTest(case=i, expected=expected):
                if expected == "type_error":
                    with self.assertRaises(TypeError):
                        self.svc.predict(payload)
                elif expected == "none":
                    self.assertIsNone(self.svc.predict(payload))
                else:
                    self.assertIsInstance(self.svc.predict(payload), bool)

    def test_original_business_rules(self):
        fields = self.p["data"]["api_fields"]
        for k in ("tx_amount", "historical_amount", "incorparation_days"):
            self.assertIsNotNone(check_payload(dict(OK, **{k: 0}), fields))
        for k in ("initial_balance", "client_income"):
            self.assertIsNone(check_payload(dict(OK, **{k: 0}), fields))      # 0 sigue permitido
            self.assertIsNotNone(check_payload(dict(OK, **{k: -1}), fields))  # negativo: ampliación
        self.assertIsNotNone(check_payload(dict(OK, tx_amount=float("inf")), fields))

    def test_missing_or_extra_fields_rejected(self):
        for bad in ({}, dict(OK, extra=1)):
            with self.assertRaises(TypeError):
                check_payload(bad, self.p["data"]["api_fields"])


try:
    from fastapi.testclient import TestClient

    from pld.api import create_app
    HAVE_API = True
except ImportError:   # sandbox sin fastapi; en tu Mac (make test) sí se ejecutan
    HAVE_API = False


@unittest.skipUnless(HAVE_API, "fastapi/httpx no instalados")
class ApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = params()
        res = train_model(small_df(p, 3000), p)
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / "model.pkl"
        joblib.dump(res.bundle, path)
        cls.client = TestClient(create_app(str(path)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_home_and_health(self):
        self.assertEqual(self.client.get("/").json(), {"mensaje": "API de modelo funcionando"})
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_predict_returns_bool(self):
        r = self.client.post("/predict", params=OK)
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json()["fraud"], bool)

    def test_masivo_contract_over_http(self):
        for i, (payload, expected) in enumerate(CASES):
            with self.subTest(case=i):
                r = self.client.post("/predict", params=payload)
                if expected == "type_error":
                    self.assertEqual(r.status_code, 422)
                elif expected == "none":
                    self.assertEqual((r.status_code, r.json()), (200, {"fraud": None}))
                else:
                    self.assertIsInstance(r.json()["fraud"], bool)


if __name__ == "__main__":
    unittest.main()
