from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ml.evaluation.churn_model_eval import ChurnEvaluationConfig, evaluate_churn_model
from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.churn_model import ChurnTrainingConfig, train_churn_model


class ChurnEvaluationTest(unittest.TestCase):
    def test_evaluate_churn_model_writes_metrics_and_error_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as synthetic_dir, tempfile.TemporaryDirectory() as feature_dir, tempfile.TemporaryDirectory() as artifact_dir, tempfile.TemporaryDirectory() as evaluation_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=31,
                    customer_count=90,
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
                    output_dir=Path(artifact_dir),
                    raw_input_dir=Path(synthetic_dir),
                    random_state=17,
                )
            )

            summary = evaluate_churn_model(
                ChurnEvaluationConfig(
                    model_path=Path(artifact_dir) / "churn_model.joblib",
                    input_path=Path(feature_dir) / "customer_churn_features.csv",
                    output_dir=Path(evaluation_dir),
                    raw_input_dir=Path(synthetic_dir),
                )
            )

            summary_path = Path(evaluation_dir) / "evaluation_summary.json"
            self.assertTrue(summary_path.exists())
            persisted_summary = json.loads(summary_path.read_text(encoding="utf-8"))

            self.assertGreater(summary["dataset"]["row_count"], 0)
            self.assertEqual(summary["dataset"]["row_count"], persisted_summary["dataset"]["row_count"])
            self.assertIn("accuracy", summary["metrics"])
            self.assertIn("f1_score", summary["metrics"])
            self.assertIn("roc_auc", summary["metrics"])
            self.assertGreaterEqual(summary["metrics"]["accuracy"], 0.0)
            self.assertLessEqual(summary["metrics"]["accuracy"], 1.0)
            self.assertIn("true_negative", summary["confusion_matrix"])
            self.assertIn("top_false_positives", summary["error_analysis"])
            self.assertIn("artifact_runtime_match", summary["library_versions"])


if __name__ == "__main__":
    unittest.main()
