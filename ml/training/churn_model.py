from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


NUMERIC_FEATURE_COLUMNS = [
    "tenure_days",
    "inactivity_days",
    "orders_last_30d",
    "sessions_last_30d",
    "events_last_30d",
    "net_revenue_last_30d",
    "discount_amount_last_30d",
    "average_order_value_last_30d",
    "average_items_per_order_last_30d",
    "return_rate_last_30d",
    "cart_abandonment_rate_last_30d",
    "coupon_engagement_rate_last_30d",
    "discount_dependency_ratio_last_30d",
]


@dataclass(frozen=True)
class ChurnTrainingConfig:
    input_path: Path
    output_dir: Path
    test_size: float = 0.25
    random_state: int = 42
    max_iter: int = 1000


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _extract_matrix(rows: list[dict[str, str]]) -> tuple[list[list[float]], list[int]]:
    features: list[list[float]] = []
    labels: list[int] = []
    for row in rows:
        features.append([float(row[column]) for column in NUMERIC_FEATURE_COLUMNS])
        labels.append(int(row["churn_label"]))
    return features, labels


def train_churn_model(config: ChurnTrainingConfig) -> dict[str, object]:
    rows = _read_rows(config.input_path)
    if len(rows) < 10:
        raise ValueError("At least 10 feature rows are required to train the churn model.")

    features, labels = _extract_matrix(rows)
    label_counts = Counter(labels)
    if len(label_counts) < 2:
        raise ValueError("Training requires both churn classes to be present in the input dataset.")

    X_train, X_test, y_train, y_test = train_test_split(
        features,
        labels,
        test_size=config.test_size,
        random_state=config.random_state,
        stratify=labels,
    )

    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    max_iter=config.max_iter,
                    class_weight="balanced",
                    random_state=config.random_state,
                ),
            ),
        ]
    )
    pipeline.fit(X_train, y_train)

    train_accuracy = pipeline.score(X_train, y_train)
    test_accuracy = pipeline.score(X_test, y_test)
    classifier = pipeline.named_steps["classifier"]
    coefficients = classifier.coef_[0]
    feature_importance = sorted(
        (
            {
                "feature": feature_name,
                "coefficient": round(float(coefficient), 6),
                "absolute_coefficient": round(abs(float(coefficient)), 6),
            }
            for feature_name, coefficient in zip(NUMERIC_FEATURE_COLUMNS, coefficients, strict=False)
        ),
        key=lambda item: item["absolute_coefficient"],
        reverse=True,
    )

    config.output_dir.mkdir(parents=True, exist_ok=True)
    artifact_payload = {
        "pipeline": pipeline,
        "feature_columns": NUMERIC_FEATURE_COLUMNS,
        "label_column": "churn_label",
        "sklearn_version": sklearn.__version__,
    }
    artifact_path = config.output_dir / "churn_model.joblib"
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
            "label_distribution": {str(key): value for key, value in sorted(label_counts.items())},
        },
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
        "training_metrics": {
            "train_accuracy": round(float(train_accuracy), 6),
            "test_accuracy": round(float(test_accuracy), 6),
        },
        "top_features": feature_importance[:5],
    }
    metadata_path = config.output_dir / "training_summary.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def _parse_args() -> ChurnTrainingConfig:
    parser = argparse.ArgumentParser(
        description="Train the RetailIQ churn classifier from engineered customer features.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=Path("data/processed/features/sample_check/customer_churn_features.csv"),
        help="Path to the customer churn feature CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/artifacts/churn_model"),
        help="Directory where the serialized model and training summary will be written.",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.25,
        help="Fraction of rows reserved for holdout validation during training.",
    )
    parser.add_argument("--random-state", type=int, default=42, help="Random seed for data splitting.")
    parser.add_argument(
        "--max-iter",
        type=int,
        default=1000,
        help="Maximum iterations for logistic regression optimization.",
    )
    args = parser.parse_args()
    return ChurnTrainingConfig(
        input_path=args.input_path,
        output_dir=args.output_dir,
        test_size=args.test_size,
        random_state=args.random_state,
        max_iter=args.max_iter,
    )


def main() -> None:
    config = _parse_args()
    metadata = train_churn_model(config)
    print(
        json.dumps(
            {
                "artifact_path": metadata["artifact_path"],
                "train_accuracy": metadata["training_metrics"]["train_accuracy"],
                "test_accuracy": metadata["training_metrics"]["test_accuracy"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
