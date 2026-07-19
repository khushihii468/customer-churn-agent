from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class FeaturePipelineTest(unittest.TestCase):
    def test_build_feature_tables_outputs_churn_and_demand_datasets(self) -> None:
        with tempfile.TemporaryDirectory() as input_tmp_dir, tempfile.TemporaryDirectory() as output_tmp_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(input_tmp_dir),
                    seed=11,
                    customer_count=40,
                    products_per_category=4,
                    lookback_days=45,
                    max_sessions_per_customer=4,
                    max_events_per_session=7,
                )
            )

            row_counts = build_feature_tables(
                FeaturePipelineConfig(
                    input_dir=Path(input_tmp_dir),
                    output_dir=Path(output_tmp_dir),
                    observation_window_days=30,
                    churn_prediction_window_days=14,
                    demand_prediction_window_days=7,
                )
            )

            customer_rows = _read_csv(Path(output_tmp_dir) / "customer_churn_features.csv")
            product_rows = _read_csv(Path(output_tmp_dir) / "product_demand_features.csv")
            manifest = json.loads((Path(output_tmp_dir) / "manifest.json").read_text(encoding="utf-8"))

            self.assertEqual(row_counts["customer_churn_features"], 40)
            self.assertEqual(row_counts["customer_churn_features"], len(customer_rows))
            self.assertEqual(row_counts["product_demand_features"], len(product_rows))
            self.assertEqual(manifest["row_counts"]["customer_churn_features"], len(customer_rows))
            self.assertEqual(manifest["config"]["observation_window_days"], 30)

            first_customer = customer_rows[0]
            self.assertIn(first_customer["churn_label"], {"0", "1"})
            self.assertGreaterEqual(int(first_customer["tenure_days"]), 0)
            self.assertGreaterEqual(float(first_customer["cart_abandonment_rate_last_30d"]), 0.0)

            first_product = product_rows[0]
            self.assertGreaterEqual(int(first_product["launch_age_days"]), 0)
            self.assertGreaterEqual(int(first_product["future_units_next_7d"]), 0)
            self.assertIn("competitor_price_gap_mean_last_7d", first_product)


if __name__ == "__main__":
    unittest.main()
