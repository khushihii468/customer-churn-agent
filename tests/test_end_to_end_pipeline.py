from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ml.evaluation.churn_model_eval import ChurnEvaluationConfig, evaluate_churn_model
from ml.explainability.shap_explanations import ExplainabilityConfig, generate_explanations
from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.inference.pricing_engine import PricingEngineConfig, generate_pricing_recommendations
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.churn_model import ChurnTrainingConfig, train_churn_model
from ml.training.demand_model import DemandTrainingConfig, train_demand_model


class EndToEndPipelineTest(unittest.TestCase):
    def test_full_pipeline_generates_serving_artifacts(self) -> None:
        with (
            tempfile.TemporaryDirectory() as synthetic_dir,
            tempfile.TemporaryDirectory() as feature_dir,
            tempfile.TemporaryDirectory() as churn_dir,
            tempfile.TemporaryDirectory() as demand_dir,
            tempfile.TemporaryDirectory() as evaluation_dir,
            tempfile.TemporaryDirectory() as pricing_dir,
            tempfile.TemporaryDirectory() as explain_dir,
        ):
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=81,
                    customer_count=100,
                    products_per_category=5,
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
                    raw_input_dir=Path(synthetic_dir),
                )
            )
            train_demand_model(
                DemandTrainingConfig(
                    input_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(demand_dir),
                    raw_input_dir=Path(synthetic_dir),
                )
            )
            evaluate_churn_model(
                ChurnEvaluationConfig(
                    model_path=Path(churn_dir) / "churn_model.joblib",
                    input_path=Path(feature_dir) / "customer_churn_features.csv",
                    output_dir=Path(evaluation_dir),
                    raw_input_dir=Path(synthetic_dir),
                )
            )
            pricing_summary = generate_pricing_recommendations(
                PricingEngineConfig(
                    churn_model_path=Path(churn_dir) / "churn_model.joblib",
                    demand_model_path=Path(demand_dir) / "demand_model.joblib",
                    customer_features_path=Path(feature_dir) / "customer_churn_features.csv",
                    product_features_path=Path(feature_dir) / "product_demand_features.csv",
                    products_path=Path(synthetic_dir) / "products.csv",
                    competitor_prices_path=Path(synthetic_dir) / "competitor_prices.csv",
                    inventory_snapshots_path=Path(synthetic_dir) / "inventory_snapshots.csv",
                    output_dir=Path(pricing_dir),
                )
            )
            explain_summary = generate_explanations(
                ExplainabilityConfig(
                    churn_model_path=Path(churn_dir) / "churn_model.joblib",
                    demand_model_path=Path(demand_dir) / "demand_model.joblib",
                    customer_features_path=Path(feature_dir) / "customer_churn_features.csv",
                    product_features_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(explain_dir),
                )
            )

            self.assertGreater(pricing_summary["row_count"], 0)
            self.assertGreater(explain_summary["customer_explanation_count"], 0)
            self.assertGreater(explain_summary["product_explanation_count"], 0)

            evaluation_payload = json.loads(
                (Path(evaluation_dir) / "evaluation_summary.json").read_text(encoding="utf-8")
            )
            self.assertIn("metrics", evaluation_payload)
            self.assertIn("error_analysis", evaluation_payload)

            explain_payload = json.loads(
                (Path(explain_dir) / "customer_churn_explanations.json").read_text(encoding="utf-8")
            )
            first_customer = next(iter(explain_payload.values()))
            self.assertGreaterEqual(len(first_customer["top_factors"]), 1)


if __name__ == "__main__":
    unittest.main()
