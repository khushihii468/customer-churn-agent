from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import joblib

from ml.features.feature_pipeline import FeaturePipelineConfig, build_feature_tables
from ml.pipelines.synthetic_data import SyntheticDataConfig, generate_dataset
from ml.training.demand_model import NUMERIC_FEATURE_COLUMNS, DemandTrainingConfig, train_demand_model


class DemandTrainingTest(unittest.TestCase):
    def test_train_demand_model_writes_artifact_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as synthetic_dir, tempfile.TemporaryDirectory() as feature_dir, tempfile.TemporaryDirectory() as artifact_dir:
            generate_dataset(
                SyntheticDataConfig(
                    output_dir=Path(synthetic_dir),
                    seed=51,
                    customer_count=90,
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

            metadata = train_demand_model(
                DemandTrainingConfig(
                    input_path=Path(feature_dir) / "product_demand_features.csv",
                    output_dir=Path(artifact_dir),
                    raw_input_dir=Path(synthetic_dir),
                    random_state=19,
                )
            )

            artifact_path = Path(artifact_dir) / "demand_model.joblib"
            summary_path = Path(artifact_dir) / "training_summary.json"
            self.assertTrue(artifact_path.exists())
            self.assertTrue(summary_path.exists())

            artifact_payload = joblib.load(artifact_path)
            self.assertEqual(artifact_payload["feature_columns"], NUMERIC_FEATURE_COLUMNS)
            self.assertIn("pipeline", artifact_payload)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertGreater(summary["dataset"]["row_count"], 25)
            self.assertGreaterEqual(summary["dataset"]["target_max"], summary["dataset"]["target_min"])
            self.assertIn("test_mae", summary["training_metrics"])
            self.assertIn("test_rmse", summary["training_metrics"])
            self.assertIn("test_r2", summary["training_metrics"])
            self.assertIn("mean_baseline", summary["baselines"])
            self.assertEqual(metadata["artifact_path"], str(artifact_path))


if __name__ == "__main__":
    unittest.main()
