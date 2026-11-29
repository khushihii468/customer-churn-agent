from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from ml.features.retail_behavior import build_behavior_snapshot
from ml.features.retail_rfm import build_rfm_dataset
from ml.training.retail_behavior_churn import calibration, inner_folds, mature_rows, review_and_evaluate


class BehaviorFeaturesTest(unittest.TestCase):
    def test_adjacent_windows_and_distinct_purchase_days(self):
        as_of = pd.Timestamp("2011-07-01")
        invoices = pd.DataFrame({
            "customer_id": ["a"] * 6 + ["b"] * 2,
            "invoice_date": [as_of - pd.Timedelta(days=days) for days in [181, 180, 90, 90, 1, 0, 20, 20]],
            "purchase_spend_gbp": [1000, 40, 20, 10, 30, 1000, 10, 20],
        })
        features = build_behavior_snapshot(invoices, as_of).set_index("customer_id")
        self.assertEqual(features.loc["a", "frequency_90d"], 3)
        self.assertEqual(features.loc["a", "previous_frequency_90d"], 1)
        self.assertEqual(features.loc["a", "frequency_change_90d"], 2)
        self.assertEqual(features.loc["a", "spend_change_90d_gbp"], 20)
        self.assertEqual(features.loc["a", "mean_purchase_gap_180d"], 89.5)
        self.assertAlmostEqual(features.loc["a", "recency_gap_ratio"], 1 / 89.5)
        self.assertTrue(pd.isna(features.loc["b", "mean_purchase_gap_180d"]))
        self.assertTrue(pd.isna(features.loc["b", "recency_gap_ratio"]))

        start, end = as_of - pd.Timedelta(days=180), as_of + pd.Timedelta(days=90)
        with_future = build_rfm_dataset(invoices, start, end, snapshot_builder=build_behavior_snapshot)
        past = build_rfm_dataset(invoices[invoices["invoice_date"].lt(as_of)], start, end,
                                 snapshot_builder=build_behavior_snapshot)
        pd.testing.assert_frame_equal(with_future.drop(columns="churn_label"), past.drop(columns="churn_label"))
        self.assertEqual(with_future.set_index("customer_id")["churn_label"].to_dict(), {"a": 0, "b": 1})

    def test_every_inner_fold_uses_only_mature_labels(self):
        dates = pd.date_range("2010-06-01", "2011-06-01", freq="MS")
        rows = pd.DataFrame([(day, label) for day in dates for label in [0, 1]], columns=["as_of", "churn_label"])
        origin = pd.Timestamp("2011-03-01")
        available = mature_rows(rows, origin)
        self.assertEqual(available["as_of"].max(), pd.Timestamp("2010-12-01"))
        for train, validation in inner_folds(available):
            self.assertLessEqual(train["as_of"].max() + pd.Timedelta(days=90), validation["as_of"].min())
            self.assertLessEqual(validation["as_of"].max() + pd.Timedelta(days=90), origin)

    def test_review_capacity_is_per_date_and_calibration_keeps_probability_one(self):
        dates = pd.to_datetime(["2011-07-01"] * 201 + ["2011-08-01"] * 201)
        rows = pd.DataFrame({"as_of": dates, "customer_id": list(range(201)) * 2,
                             "churn_label": [1] * 200 + [0] + [0] * 200 + [1]})
        scores = np.full(len(rows), 0.5)
        metrics = review_and_evaluate(rows, scores, scores, 0.5)
        self.assertEqual([row["reviewed"] for row in metrics["review"]["by_snapshot"]], [200, 200])
        self.assertEqual(metrics["review"]["mean_precision"], 0.5)
        bins = calibration(np.array([0, 1]), np.array([0.0, 1.0]))["bins"]
        self.assertEqual([bins[0]["rows"], bins[-1]["rows"]], [1, 1])


if __name__ == "__main__":
    unittest.main()
