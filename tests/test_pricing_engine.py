from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.inference.pricing_engine import PricingEngineConfig, generate_pricing_recommendations
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.churn_model import ChurnTrainingConfig, train_churn_model
from ml.training.demand_model import DemandTrainingConfig, train_demand_model


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class PricingEngineTest(unittest.TestCase):
    def test_generate_pricing_recommendations_writes_batch_output(self) -> None:
        with tempfile.TemporaryDirectory() as synthetic_dir, tempfile.TemporaryDirectory() as feature_dir, tempfile.TemporaryDirectory() as churn_artifact_dir, tempfile.TemporaryDirectory() as demand_artifact_dir, tempfile.TemporaryDirectory() as output_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=61,
                    customer_count=60,
                    products_per_category=4,
                    lookback_days=45,
                    max_sessions_per_customer=4,
                    max_events_per_session=7,
                )
            )
            build_feature_tables(
                FeaturePipelineConfig(
                    input_dir=Path(synthetic_dir),
                    output_dir=Path(feature_dir),
                )
            )
            train_churn_model(
                ChurnTrainingConfig(
                    input_path=Path(feature_dir) / "customer_churn_features.csv",
                    output_dir=Path(churn_artifact_dir),
                    raw_input_dir=Path(synthetic_dir),
                )
            )
            train_demand_model(
                DemandTrainingConfig(
                    input_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(demand_artifact_dir),
                    raw_input_dir=Path(synthetic_dir),
                )
            )

            summary = generate_pricing_recommendations(
                PricingEngineConfig(
                    churn_model_path=Path(churn_artifact_dir) / "churn_model.joblib",
                    demand_model_path=Path(demand_artifact_dir) / "demand_model.joblib",
                    customer_features_path=Path(feature_dir) / "customer_churn_features.csv",
                    product_features_path=Path(feature_dir) / "product_demand_features.csv",
                    products_path=Path(synthetic_dir) / "products.csv",
                    competitor_prices_path=Path(synthetic_dir) / "competitor_prices.csv",
                    inventory_snapshots_path=Path(synthetic_dir) / "inventory_snapshots.csv",
                    output_dir=Path(output_dir),
                )
            )

            output_path = Path(output_dir) / "pricing_recommendations.csv"
            summary_path = Path(output_dir) / "pricing_summary.json"
            self.assertTrue(output_path.exists())
            self.assertTrue(summary_path.exists())

            rows = _read_csv(output_path)
            persisted_summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["row_count"], len(rows))
            self.assertEqual(persisted_summary["row_count"], len(rows))
            self.assertGreater(len(rows), 0)

            first_row = rows[0]
            self.assertIn("recommended_discount_pct", first_row)
            self.assertIn("recommended_price", first_row)
            self.assertIn("reason_1", first_row)
            self.assertGreaterEqual(float(first_row["recommended_discount_pct"]), 0.0)
            self.assertLessEqual(float(first_row["recommended_discount_pct"]), 15.0)


if __name__ == "__main__":
    unittest.main()
