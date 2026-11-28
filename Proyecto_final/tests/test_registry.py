"""Pruebas de versionado de modelos y artefactos."""
import tempfile
import unittest
from pathlib import Path

from helpers import params, small_df
from pld.registry import Registry, RegistryError
from pld.model import train_model

GATE_OK = {"passed": True, "checks": []}
GATE_KO = {"passed": False, "checks": []}


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = params()
        cls.res = train_model(small_df(cls.p, 3000), cls.p)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reg = Registry(Path(self.tmp.name) / "reg", 3)

    def tearDown(self):
        self.tmp.cleanup()

    def register(self, gate=GATE_OK):
        return self.reg.register(self.res.bundle, self.res.metrics, gate, self.p, "abc123")

    def test_versions_increment(self):
        self.assertEqual([self.register(), self.register()], ["3.1", "3.2"])
        self.assertEqual(self.reg.versions(), ["3.1", "3.2"])

    def test_metadata_is_traceable(self):
        m = self.reg.meta(self.register())
        for k in ("git_sha", "data_sha256", "params_sha256", "model_sha256", "metrics", "libs", "threshold"):
            self.assertIn(k, m)

    def test_tampering_is_detected(self):
        v = self.register()
        self.assertTrue(self.reg.verify(v))
        art = Path(self.tmp.name) / "reg" / "versions" / v / "model.pkl"
        art.write_bytes(art.read_bytes() + b"x")
        self.assertFalse(self.reg.verify(v))
        with self.assertRaises(RegistryError):
            self.reg.load(v)

    def test_rejected_model_cannot_be_promoted(self):
        v = self.register(GATE_KO)
        with self.assertRaises(RegistryError):
            self.reg.promote(v, "staging")

    def test_production_requires_staging_first(self):
        v = self.register()
        with self.assertRaises(RegistryError):
            self.reg.promote(v, "production")
        self.reg.promote(v, "staging")
        self.reg.promote(v, "production")
        self.assertEqual(self.reg.stages()["production"], v)

    def test_export_copies_model_and_metadata(self):
        v = self.register()
        self.reg.promote(v, "staging")
        out = self.reg.export("staging", Path(self.tmp.name) / "current")
        self.assertTrue(out.exists() and out.with_name("metadata.json").exists())


if __name__ == "__main__":
    unittest.main()
