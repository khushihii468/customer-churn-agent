from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from ml.training.windowed_datasets import WindowedDatasetConfig, build_windowed_churn_rows


@dataclass(frozen=True)
class ChurnEvaluationConfig:
    model_path: Path
    input_path: Path
    output_dir: Path
    raw_input_dir: Path | None = None
    positive_class_threshold: float | None = None
    anchor_step_days: int = 1


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _infer_raw_input_dir(input_path: Path) -> Path | None:
    parts = list(input_path.parts)
    try:
        feature_index = parts.index("features")
    except ValueError:
        return None
    candidate_parts = parts[:]
    candidate_parts[feature_index] = "synthetic"
    candidate = Path(*candidate_parts[:-1])
    return candidate if candidate.exists() else None


def _load_rows(config: ChurnEvaluationConfig, artifact_payload: dict[str, object]) -> tuple[list[dict[str, object]], str]:
    raw_input_dir = config.raw_input_dir or Path(str(artifact_payload.get("raw_input_dir", ""))) if artifact_payload.get("raw_input_dir") else None
    inferred = _infer_raw_input_dir(config.input_path)
    raw_source = raw_input_dir if raw_input_dir and raw_input_dir.exists() else inferred

    if raw_source and (raw_source / "manifest.json").exists():
        rows = build_windowed_churn_rows(
            WindowedDatasetConfig(
                raw_input_dir=raw_source,
                anchor_step_days=config.anchor_step_days,
            )
        )
        holdout_customer_ids = set(str(value) for value in artifact_payload.get("holdout_customer_ids", []))
        if holdout_customer_ids:
            rows = [row for row in rows if str(row["customer_id"]) in holdout_customer_ids]
        return rows, "windowed_raw_holdout"

    return _read_rows(config.input_path), "feature_csv"


def evaluate_churn_model(config: ChurnEvaluationConfig) -> dict[str, object]:
    artifact_payload = joblib.load(config.model_path)
    pipeline = artifact_payload["pipeline"]
    feature_columns: list[str] = artifact_payload["feature_columns"]
    label_column: str = artifact_payload["label_column"]
    artifact_sklearn_version = artifact_payload.get("sklearn_version")
    threshold = (
        config.positive_class_threshold
        if config.positive_class_threshold is not None
        else float(artifact_payload.get("decision_threshold", 0.5))
    )

    rows, evaluation_source = _load_rows(config, artifact_payload)
    if not rows:
        raise ValueError("Evaluation requires at least one feature row.")

    features = [[float(row[column]) for column in feature_columns] for row in rows]
    labels = [int(row[label_column]) for row in rows]
    customer_ids = [row["customer_id"] for row in rows]

    probabilities = pipeline.predict_proba(features)[:, 1]
    predictions = [1 if score >= threshold else 0 for score in probabilities]

    accuracy = accuracy_score(labels, predictions)
    precision = precision_score(labels, predictions, zero_division=0)
    recall = recall_score(labels, predictions, zero_division=0)
    f1 = f1_score(labels, predictions, zero_division=0)
    roc_auc = roc_auc_score(labels, probabilities) if len(set(labels)) > 1 else None
    tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()

    false_positives = []
    false_negatives = []
    for customer_id, actual, predicted, probability in zip(customer_ids, labels, predictions, probabilities, strict=False):
        record = {
            "customer_id": customer_id,
            "actual_label": actual,
            "predicted_label": predicted,
            "predicted_churn_probability": round(float(probability), 6),
        }
        if actual == 0 and predicted == 1:
            false_positives.append(record)
        elif actual == 1 and predicted == 0:
            false_negatives.append(record)

    false_positives.sort(key=lambda row: row["predicted_churn_probability"], reverse=True)
    false_negatives.sort(key=lambda row: row["predicted_churn_probability"])

    evaluation_summary = {
        "model_path": str(config.model_path),
        "input_path": str(config.input_path),
        "config": {
            **asdict(config),
            "model_path": str(config.model_path),
            "input_path": str(config.input_path),
            "output_dir": str(config.output_dir),
            "raw_input_dir": str(config.raw_input_dir) if config.raw_input_dir else None,
        },
        "evaluation_source": evaluation_source,
        "library_versions": {
            "runtime_scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "artifact_scikit_learn": artifact_sklearn_version,
            "artifact_runtime_match": artifact_sklearn_version == sklearn.__version__,
        },
        "dataset": {
            "row_count": len(rows),
            "positive_labels": sum(labels),
            "negative_labels": len(labels) - sum(labels),
        },
        "metrics": {
            "accuracy": round(float(accuracy), 6),
            "precision": round(float(precision), 6),
            "recall": round(float(recall), 6),
            "f1_score": round(float(f1), 6),
            "roc_auc": round(float(roc_auc), 6) if roc_auc is not None else None,
            "decision_threshold": round(float(threshold), 6),
        },
        "confusion_matrix": {
            "true_negative": int(tn),
            "false_positive": int(fp),
            "false_negative": int(fn),
            "true_positive": int(tp),
        },
        "error_analysis": {
            "top_false_positives": false_positives[:5],
            "top_false_negatives": false_negatives[:5],
        },
    }

    config.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = config.output_dir / "evaluation_summary.json"
    summary_path.write_text(json.dumps(evaluation_summary, indent=2), encoding="utf-8")
    return evaluation_summary


def _parse_args() -> ChurnEvaluationConfig:
    parser = argparse.ArgumentParser(
        description="Evaluate the RetailIQ churn classifier on the untouched holdout set when available.",
    )
    parser.add_argument(
        "--model-path",
        type=Path,
        default=Path("ml/artifacts/churn_model/churn_model.joblib"),
        help="Path to the serialized churn model artifact.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=Path("data/processed/features/sample_check/customer_churn_features.csv"),
        help="Path to the customer churn feature CSV used for fallback evaluation.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/evaluation/churn_model"),
        help="Directory where evaluation outputs will be written.",
    )
    parser.add_argument(
        "--raw-input-dir",
        type=Path,
        default=None,
        help="Optional raw synthetic directory used to rebuild rolling holdout rows.",
    )
    parser.add_argument(
        "--positive-class-threshold",
        type=float,
        default=None,
        help="Optional probability threshold override used to convert probabilities into churn predictions.",
    )
    parser.add_argument("--anchor-step-days", type=int, default=1)
    args = parser.parse_args()
    return ChurnEvaluationConfig(
        model_path=args.model_path,
        input_path=args.input_path,
        output_dir=args.output_dir,
        raw_input_dir=args.raw_input_dir,
        positive_class_threshold=args.positive_class_threshold,
        anchor_step_days=args.anchor_step_days,
    )


def main() -> None:
    config = _parse_args()
    summary = evaluate_churn_model(config)
    print(
        json.dumps(
            {
                "output_dir": str(config.output_dir),
                "accuracy": summary["metrics"]["accuracy"],
                "f1_score": summary["metrics"]["f1_score"],
                "roc_auc": summary["metrics"]["roc_auc"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
