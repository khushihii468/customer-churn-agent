from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.explainability.retail_churn_shap import explain_predictions
from ml.training.retail_churn import FEATURES, LABEL, choose_threshold, fit_and_select, split_by_date, train_and_export


def example_snapshots() -> pd.DataFrame:
    rows = []
    for day in ["2010-12-01", "2010-12-02", "2011-03-01", "2011-04-02", "2011-04-03", "2011-07-01"]:
        for number in range(100):
            label = number % 2
            rows.append({
                "customer_id": str(number), "as_of": pd.Timestamp(day),
                "recency_days": 5 + label * 30 + number % 10,
                "frequency_90d": 5 - label * 2 + number % 5,
                "monetary_90d_gbp": 100 + number * 30,
                LABEL: label,
            })
    return pd.DataFrame(rows)


class RetailChurnTest(unittest.TestCase):
    def setUp(self):
        self.rows = example_snapshots()
        self.splits = split_by_date(self.rows, pd.Timestamp("2011-03-01"), pd.Timestamp("2011-07-01"))

    def test_split_excludes_overlapping_label_windows(self):
        dates = {
            name: split["as_of"].dt.strftime("%Y-%m-%d").unique().tolist()
            for name, split in self.splits.items()
        }
        self.assertEqual(dates, {
            "train": ["2010-12-01"],
            "validation": ["2011-03-01", "2011-04-02"],
            "test": ["2011-07-01"],
            "excluded": ["2010-12-02", "2011-04-03"],
        })

    def test_validation_threshold_uses_the_highest_in_an_f1_tie(self):
        self.assertEqual(choose_threshold(pd.Series([1, 0, 0, 1]), np.array([4, 3, 2, 1])), 4)

    def test_preprocessing_is_fitted_only_on_training_features(self):
        train = self.splits["train"]
        validation = self.splits["validation"].copy()
        validation["recency_days"] += 100
        models, _, _ = fit_and_select(train, validation)

        scaler = models["logistic_regression"].named_steps["scale"]
        np.testing.assert_allclose(scaler.mean_, train[FEATURES].mean())
        self.assertEqual(scaler.n_samples_seen_, len(train))

    def test_both_shap_paths_reconstruct_positive_class_probabilities(self):
        train, validation = self.splits["train"], self.splits["validation"]
        models, _, _ = fit_and_select(train, validation)
        features = self.splits["test"][FEATURES].iloc[:12]
        for name, model in models.items():
            with self.subTest(model=name):
                explanations, report = explain_predictions(model, features, train[FEATURES])
                self.assertEqual(report["verified_rows"], len(features))
                self.assertEqual(report["output_space"], "log_odds" if name == "logistic_regression" else "probability")
                self.assertTrue(explanations.filter(regex=r"^shap_(recency|frequency|monetary)").abs().gt(0).any().any())
                np.testing.assert_allclose(
                    explanations["shap_reconstructed_probability"], model.predict_proba(features)[:, 1],
                    atol=report["absolute_tolerance"], rtol=0,
                )

    def test_exports_holdout_and_test_labels_cannot_change_selection(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            source = folder / "features.csv"
            self.rows.to_csv(source, index=False)
            report = train_and_export(source, folder / "original")

            changed = self.rows.copy()
            test_rows = changed["as_of"].eq(pd.Timestamp("2011-07-01"))
            changed.loc[test_rows, LABEL] = 1 - changed.loc[test_rows, LABEL]
            changed.to_csv(source, index=False)
            inverted = train_and_export(source, folder / "inverted")

            self.assertEqual(inverted["selection"], report["selection"])
            self.assertEqual(inverted["validation"], report["validation"])
            self.assertNotEqual(inverted["test"], report["test"])
            self.assertTrue((folder / "original" / "evaluation.json").is_file())

            batch = pd.read_csv(folder / "original" / "batch_predictions.csv")
            artifact = joblib.load(folder / "original" / "churn_model.joblib")
            self.assertEqual(batch["as_of"].unique().tolist(), ["2011-07-01"])
            self.assertEqual(len(batch), len(self.splits["test"]))
            np.testing.assert_allclose(batch["churn_probability"], artifact["pipeline"].predict_proba(batch[FEATURES])[:, 1])
            np.testing.assert_array_equal(batch["predicted_churn"], batch["churn_probability"] >= artifact["threshold"])


if __name__ == "__main__":
    unittest.main()
