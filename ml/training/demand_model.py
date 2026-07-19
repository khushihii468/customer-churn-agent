from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


NUMERIC_FEATURE_COLUMNS = [
    "category_id",
    "launch_age_days",
    "units_sold_last_30d",
    "orders_with_product_last_30d",
    "revenue_last_30d",
    "average_sold_price_last_30d",
    "average_discount_pct_last_30d",
    "average_margin_last_30d",
    "inventory_on_hand_mean_last_7d",
    "inventory_reserved_mean_last_7d",
    "competitor_price_gap_mean_last_7d",
]


@dataclass(frozen=True)
class DemandTrainingConfig:
    input_path: Path
    output_dir: Path
    test_size: float = 0.25
    random_state: int = 42
    n_estimators: int = 200
    max_depth: int | None = 8


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _extract_matrix(rows: list[dict[str, str]]) -> tuple[list[list[float]], list[float]]:
    features: list[list[float]] = []
    targets: list[float] = []
    for row in rows:
        features.append([float(row[column]) for column in NUMERIC_FEATURE_COLUMNS])
        targets.append(float(row["future_units_next_7d"]))
    return features, targets


def train_demand_model(config: DemandTrainingConfig) -> dict[str, object]:
    rows = _read_rows(config.input_path)
    if len(rows) < 12:
        raise ValueError("At least 12 feature rows are required to train the demand model.")

    features, targets = _extract_matrix(rows)
    X_train, X_test, y_train, y_test = train_test_split(
        features,
        targets,
        test_size=config.test_size,
        random_state=config.random_state,
    )

    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=config.n_estimators,
                    max_depth=config.max_depth,
                    random_state=config.random_state,
                ),
            ),
        ]
    )
    pipeline.fit(X_train, y_train)

    train_predictions = pipeline.predict(X_train)
    test_predictions = pipeline.predict(X_test)
    regressor = pipeline.named_steps["regressor"]
    feature_importance = sorted(
        (
            {
                "feature": feature_name,
                "importance": round(float(importance), 6),
            }
            for feature_name, importance in zip(NUMERIC_FEATURE_COLUMNS, regressor.feature_importances_, strict=False)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )

    train_mae = mean_absolute_error(y_train, train_predictions)
    test_mae = mean_absolute_error(y_test, test_predictions)
    train_rmse = math.sqrt(mean_squared_error(y_train, train_predictions))
    test_rmse = math.sqrt(mean_squared_error(y_test, test_predictions))
    train_r2 = r2_score(y_train, train_predictions)
    test_r2 = r2_score(y_test, test_predictions)

    config.output_dir.mkdir(parents=True, exist_ok=True)
    artifact_payload = {
        "pipeline": pipeline,
        "feature_columns": NUMERIC_FEATURE_COLUMNS,
        "target_column": "future_units_next_7d",
        "sklearn_version": sklearn.__version__,
    }
    artifact_path = config.output_dir / "demand_model.joblib"
    joblib.dump(artifact_payload, artifact_path)

    metadata = {
        "input_path": str(config.input_path),
        "artifact_path": str(artifact_path),
        "config": {
            **asdict(config),
            "input_path": str(config.input_path),
            "output_dir": str(config.output_dir),
        },
        "dataset": {
            "row_count": len(rows),
            "train_row_count": len(X_train),
            "test_row_count": len(X_test),
            "target_min": min(targets),
            "target_max": max(targets),
            "target_mean": round(sum(targets) / len(targets), 6),
        },
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
        "training_metrics": {
            "train_mae": round(float(train_mae), 6),
            "test_mae": round(float(test_mae), 6),
            "train_rmse": round(float(train_rmse), 6),
            "test_rmse": round(float(test_rmse), 6),
            "train_r2": round(float(train_r2), 6),
            "test_r2": round(float(test_r2), 6),
        },
        "top_features": feature_importance[:5],
    }
    metadata_path = config.output_dir / "training_summary.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def _parse_args() -> DemandTrainingConfig:
    parser = argparse.ArgumentParser(
        description="Train the RetailIQ demand regressor from engineered product features.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=Path("data/processed/features/sample_check/product_demand_features.csv"),
        help="Path to the product demand feature CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/artifacts/demand_model"),
        help="Directory where the serialized model and training summary will be written.",
    )
    parser.add_argument("--test-size", type=float, default=0.25, help="Fraction reserved for holdout validation.")
    parser.add_argument("--random-state", type=int, default=42, help="Random seed for split and training.")
    parser.add_argument("--n-estimators", type=int, default=200, help="Number of trees in the random forest.")
    parser.add_argument("--max-depth", type=int, default=8, help="Maximum tree depth.")
    args = parser.parse_args()
    return DemandTrainingConfig(
        input_path=args.input_path,
        output_dir=args.output_dir,
        test_size=args.test_size,
        random_state=args.random_state,
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
    )


def main() -> None:
    config = _parse_args()
    metadata = train_demand_model(config)
    print(
        json.dumps(
            {
                "artifact_path": metadata["artifact_path"],
                "test_mae": metadata["training_metrics"]["test_mae"],
                "test_rmse": metadata["training_metrics"]["test_rmse"],
                "test_r2": metadata["training_metrics"]["test_r2"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
