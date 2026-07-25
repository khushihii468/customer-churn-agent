from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ml.explainability.shap_explanations import ExplainabilityConfig, generate_explanations
from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.churn_model import ChurnTrainingConfig, train_churn_model
from ml.training.demand_model import DemandTrainingConfig, train_demand_model


class ShapExplainabilityTest(unittest.TestCase):
    def test_generate_explanations_writes_customer_and_product_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as synthetic_dir, tempfile.TemporaryDirectory() as feature_dir, tempfile.TemporaryDirectory() as churn_dir, tempfile.TemporaryDirectory() as demand_dir, tempfile.TemporaryDirectory() as output_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=71,
                    customer_count=80,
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
                    output_dir=Path(churn_dir),
                )
            )
            train_demand_model(
                DemandTrainingConfig(
                    input_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(demand_dir),
                )
            )

            summary = generate_explanations(
                ExplainabilityConfig(
                    churn_model_path=Path(churn_dir) / "churn_model.joblib",
                    demand_model_path=Path(demand_dir) / "demand_model.joblib",
                    customer_features_path=Path(feature_dir) / "customer_churn_features.csv",
                    product_features_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(output_dir),
                )
            )

            customer_path = Path(output_dir) / "customer_churn_explanations.json"
            product_path = Path(output_dir) / "product_demand_explanations.json"
            self.assertTrue(customer_path.exists())
            self.assertTrue(product_path.exists())
            self.assertGreater(summary["customer_explanation_count"], 0)
            self.assertGreater(summary["product_explanation_count"], 0)

            customer_payload = json.loads(customer_path.read_text(encoding="utf-8"))
            product_payload = json.loads(product_path.read_text(encoding="utf-8"))
            first_customer = next(iter(customer_payload.values()))
            first_product = next(iter(product_payload.values()))

            self.assertGreaterEqual(len(first_customer["top_factors"]), 1)
            self.assertGreaterEqual(len(first_product["top_factors"]), 1)
            self.assertIn("label", first_customer["top_factors"][0])
            self.assertIn("direction", first_product["top_factors"][0])


if __name__ == "__main__":
    unittest.main()
