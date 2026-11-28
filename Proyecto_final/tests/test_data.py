"""Pruebas automatizadas DE DATOS."""
import unittest

import numpy as np
import pandas as pd

from helpers import params, small_df
from pld.data import generate_synthetic, validate_dataframe


class DataTests(unittest.TestCase):
    def setUp(self):
        self.p = params()
        self.d = self.p["data"]
        self.df = small_df(self.p)
        self.target = self.d["target"]

    def validate(self, df):
        return validate_dataframe(df, self.d["features"], self.target, self.d["validation"])

    def test_valid_dataset_passes(self):
        r = self.validate(self.df)
        self.assertTrue(r.ok, r.errors)

    def test_schema_matches_original_training_columns(self):
        self.assertEqual(list(self.df.columns),
                         ["INIT_BALANCE", "TX_AMOUNT", "CLIENT_INCOMES", "HIST_AMOUNT", "INCORPORATION", "IS_FRAUD"])

    def test_missing_column_fails(self):
        self.assertIn("schema", self.validate(self.df.drop(columns=["TX_AMOUNT"])).errors[0])

    def test_extra_column_is_only_a_warning(self):
        r = self.validate(self.df.assign(OTRA=1))
        self.assertTrue(r.ok and r.warnings)

    def test_nulls_fail(self):
        df = self.df.copy()
        df.loc[:10, "CLIENT_INCOMES"] = np.nan
        self.assertTrue(any(e.startswith("nulos") for e in self.validate(df).errors))

    def test_negative_amount_fails(self):
        df = self.df.copy()
        df.loc[0, "TX_AMOUNT"] = -5
        self.assertTrue(any("rango" in e for e in self.validate(df).errors))

    def test_non_binary_label_fails(self):
        df = self.df.copy()
        df.loc[0, self.target] = 2
        self.assertTrue(any("etiqueta" in e for e in self.validate(df).errors))

    def test_fraud_rate_out_of_range_fails(self):
        df = self.df.copy()
        df[self.target] = 0
        self.assertTrue(any("balance" in e for e in self.validate(df).errors))

    def test_too_few_rows_fails(self):
        self.assertTrue(any("volumen" in e for e in self.validate(self.df.head(100)).errors))

    def test_duplicates_fail(self):
        df = self.df.head(1000)
        dup = pd.concat([df] + [df.head(200)] * 3, ignore_index=True)
        self.assertTrue(any("duplicados" in e for e in self.validate(dup).errors))

    def test_non_numeric_feature_fails(self):
        df = self.df.copy()
        df["TX_AMOUNT"] = df["TX_AMOUNT"].astype(str)
        self.assertTrue(any("tipo" in e for e in self.validate(df).errors))

    def test_generator_is_deterministic(self):
        a = generate_synthetic(500, 1, self.d["features"], self.target)
        b = generate_synthetic(500, 1, self.d["features"], self.target)
        self.assertTrue(a.equals(b))


if __name__ == "__main__":
    unittest.main()
