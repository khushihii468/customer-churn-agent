from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import joblib

from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.churn_model import NUMERIC_FEATURE_COLUMNS, ChurnTrainingConfig, train_churn_model


class ChurnTrainingTest(unittest.TestCase):
    def test_train_churn_model_writes_artifact_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as synthetic_dir, tempfile.TemporaryDirectory() as feature_dir, tempfile.TemporaryDirectory() as artifact_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=21,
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

            metadata = train_churn_model(
                ChurnTrainingConfig(
                    input_path=Path(feature_dir) / "customer_churn_features.csv",
                    output_dir=Path(artifact_dir),
                    test_size=0.25,
                    random_state=13,
                )
            )

            artifact_path = Path(artifact_dir) / "churn_model.joblib"
            summary_path = Path(artifact_dir) / "training_summary.json"
            self.assertTrue(artifact_path.exists())
            self.assertTrue(summary_path.exists())

            artifact_payload = joblib.load(artifact_path)
            self.assertEqual(artifact_payload["feature_columns"], NUMERIC_FEATURE_COLUMNS)
            self.assertIn("pipeline", artifact_payload)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["dataset"]["row_count"], 80)
            self.assertIn("0", summary["dataset"]["label_distribution"])
            self.assertIn("1", summary["dataset"]["label_distribution"])
            self.assertGreaterEqual(summary["training_metrics"]["train_accuracy"], 0.0)
            self.assertGreaterEqual(summary["training_metrics"]["test_accuracy"], 0.0)
            self.assertLessEqual(summary["training_metrics"]["test_accuracy"], 1.0)
            self.assertEqual(metadata["artifact_path"], str(artifact_path))


if __name__ == "__main__":
    unittest.main()
