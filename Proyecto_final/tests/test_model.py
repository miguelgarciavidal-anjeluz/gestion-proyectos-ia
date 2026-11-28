"""Pruebas DEL MODELO (ModelEvaluator / PLDEvaluatorModels) y del quality gate."""
import unittest

import numpy as np

from helpers import params, small_df
from pld.evaluate import evaluate_gate
from pld.model import ModelEvaluator, train_model

SEARCH = {"start": 0.10, "stop": 0.95, "step": 0.01, "min_f1": 0.90, "min_precision": 0.89, "fallback": 0.5}


class ThresholdTests(unittest.TestCase):
    def test_finds_threshold_when_classes_separate(self):
        y = np.array([0] * 500 + [1] * 500)
        proba = np.r_[np.full(500, 0.2), np.full(500, 0.8)]
        ev = ModelEvaluator("t", None)
        t, f1, prec = ev.find_best_threshold(y, proba, SEARCH)
        self.assertTrue(0.2 < t <= 0.8 and f1 > 0.9 and prec > 0.89)
        self.assertFalse(ev.threshold_fallback)

    def test_falls_back_to_0_5_when_minimums_unreachable(self):
        rng = np.random.default_rng(0)
        y = rng.integers(0, 2, 1000)
        ev = ModelEvaluator("t", None)
        t, f1, prec = ev.find_best_threshold(y, rng.random(1000), SEARCH)
        self.assertEqual((t, f1, prec), (0.5, 0, 0))
        self.assertTrue(ev.threshold_fallback)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = params()
        cls.df = small_df(cls.p, 5000)
        cls.res = train_model(cls.df, cls.p)

    def test_metrics_are_sane(self):
        m = self.res.metrics
        self.assertGreater(m["ROC_AUC"], 0.9)
        for k in ("Precision", "Recall", "F1", "Specificity", "FPR", "FNR", "alert_rate"):
            self.assertTrue(0.0 <= m[k] <= 1.0, k)
        self.assertAlmostEqual(m["FPR"], 1 - m["Specificity"], places=9)

    def test_three_way_split_is_disjoint_and_complete(self):
        r = self.res
        self.assertEqual(r.n_train + r.n_validation + r.n_test, len(self.df))
        self.assertAlmostEqual(r.n_test / len(self.df), 0.2, places=2)
        self.assertAlmostEqual(r.n_validation / (r.n_train + r.n_validation), 1 / 3, places=2)

    def test_bundle_carries_threshold_and_schema(self):
        b = self.res.bundle
        self.assertEqual(b["threshold"], self.res.metrics["threshold"])
        self.assertEqual(b["features"], self.p["data"]["features"])
        self.assertIn("pipeline", b)

    def test_confidence_interval_reported(self):
        self.assertRegex(self.res.metrics["intervalo_confianza"], r"^\(\d\.\d{4}, \d\.\d{4}\)$")

    def test_training_is_reproducible(self):
        again = train_model(self.df, self.p)
        self.assertEqual(again.metrics["threshold"], self.res.metrics["threshold"])
        self.assertEqual(again.metrics["tp"], self.res.metrics["tp"])

    def test_gate_passes_and_fails(self):
        ok = {"precision": .95, "recall": .93, "f1": .94, "fpr": .01, "fnr": .07, "alert_rate": .2}
        self.assertTrue(evaluate_gate(ok, self.p["gate"]).passed)
        g = evaluate_gate(dict(ok, recall=0.5), self.p["gate"])
        self.assertFalse(g.passed)
        self.assertEqual([c["metric"] for c in g.checks if not c["ok"]], ["recall"])


if __name__ == "__main__":
    unittest.main()
