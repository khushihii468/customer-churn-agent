from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import ParameterGrid, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

from ml.training.windowed_datasets import WindowedDatasetConfig, build_windowed_churn_rows


NUMERIC_FEATURE_COLUMNS = [
    "tenure_days",
    "inactivity_days",
    "orders_last_30d",
    "orders_last_7d",
    "sessions_last_30d",
    "sessions_last_7d",
    "events_last_30d",
    "events_last_7d",
    "net_revenue_last_30d",
    "net_revenue_last_7d",
    "discount_amount_last_30d",
    "average_order_value_last_30d",
    "average_items_per_order_last_30d",
    "return_rate_last_30d",
    "cart_abandonment_rate_last_30d",
    "coupon_engagement_rate_last_30d",
    "discount_dependency_ratio_last_30d",
    "orders_per_session_last_30d",
    "revenue_per_session_last_30d",
    "events_per_session_last_30d",
    "active_days_last_30d",
]


@dataclass(frozen=True)
class ChurnTrainingConfig:
    input_path: Path
    output_dir: Path
    raw_input_dir: Path | None = None
    random_state: int = 42
    holdout_folds: int = 5
    cv_folds: int = 4
    threshold_grid_size: int = 31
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


def _load_training_rows(config: ChurnTrainingConfig) -> tuple[list[dict[str, object]], str]:
    raw_input_dir = config.raw_input_dir or _infer_raw_input_dir(config.input_path)
    if raw_input_dir and (raw_input_dir / "manifest.json").exists():
        rows = build_windowed_churn_rows(
            WindowedDatasetConfig(
                raw_input_dir=raw_input_dir,
                anchor_step_days=config.anchor_step_days,
            )
        )
        return rows, "windowed_raw"

    rows = _read_rows(config.input_path)
    return rows, "feature_csv"


def _extract_matrix(rows: list[dict[str, object]]) -> tuple[list[list[float]], list[int], list[str]]:
    features: list[list[float]] = []
    labels: list[int] = []
    groups: list[str] = []
    for row in rows:
        features.append([float(row[column]) for column in NUMERIC_FEATURE_COLUMNS])
        labels.append(int(row["churn_label"]))
        groups.append(str(row["customer_id"]))
    return features, labels, groups


def _logistic_pipeline(*, class_weight: str | None, random_state: int) -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    max_iter=2000,
                    class_weight=class_weight,
                    random_state=random_state,
                ),
            ),
        ]
    )


def _rf_pipeline(*, n_estimators: int, max_depth: int | None, min_samples_leaf: int, class_weight: str | None, random_state: int) -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    min_samples_leaf=min_samples_leaf,
                    class_weight=class_weight,
                    random_state=random_state,
                ),
            ),
        ]
    )


def _hgb_pipeline(*, learning_rate: float, max_depth: int | None, min_samples_leaf: int, max_leaf_nodes: int, random_state: int) -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "classifier",
                HistGradientBoostingClassifier(
                    learning_rate=learning_rate,
                    max_depth=max_depth,
                    min_samples_leaf=min_samples_leaf,
                    max_leaf_nodes=max_leaf_nodes,
                    random_state=random_state,
                ),
            ),
        ]
    )


def _candidate_specs(random_state: int) -> list[dict[str, object]]:
    return [
        {
            "name": "logistic_regression",
            "grid": {"class_weight": [None, "balanced"]},
            "builder": lambda params: _logistic_pipeline(
                class_weight=params["class_weight"],
                random_state=random_state,
            ),
            "uses_sample_weight": False,
        },
        {
            "name": "random_forest",
            "grid": {
                "n_estimators": [200, 400],
                "max_depth": [4, 8, None],
                "min_samples_leaf": [1, 3],
                "class_weight": [None, "balanced"],
            },
            "builder": lambda params: _rf_pipeline(
                n_estimators=params["n_estimators"],
                max_depth=params["max_depth"],
                min_samples_leaf=params["min_samples_leaf"],
                class_weight=params["class_weight"],
                random_state=random_state,
            ),
            "uses_sample_weight": False,
        },
        {
            "name": "hist_gradient_boosting",
            "grid": {
                "learning_rate": [0.03, 0.1],
                "max_depth": [3, None],
                "min_samples_leaf": [5, 10],
                "max_leaf_nodes": [15, 31],
            },
            "builder": lambda params: _hgb_pipeline(
                learning_rate=params["learning_rate"],
                max_depth=params["max_depth"],
                min_samples_leaf=params["min_samples_leaf"],
                max_leaf_nodes=params["max_leaf_nodes"],
                random_state=random_state,
            ),
            "uses_sample_weight": True,
        },
    ]


def _metric_summary(labels: list[int], probabilities: list[float], threshold: float) -> dict[str, object]:
    predictions = [1 if score >= threshold else 0 for score in probabilities]
    accuracy = accuracy_score(labels, predictions)
    precision = precision_score(labels, predictions, zero_division=0)
    recall = recall_score(labels, predictions, zero_division=0)
    f1 = f1_score(labels, predictions, zero_division=0)
    roc_auc = roc_auc_score(labels, probabilities) if len(set(labels)) > 1 else None
    tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()
    return {
        "accuracy": round(float(accuracy), 6),
        "precision": round(float(precision), 6),
        "recall": round(float(recall), 6),
        "f1_score": round(float(f1), 6),
        "roc_auc": round(float(roc_auc), 6) if roc_auc is not None else None,
        "confusion_matrix": {
            "true_negative": int(tn),
            "false_positive": int(fp),
            "false_negative": int(fn),
            "true_positive": int(tp),
        },
    }


def _fit_with_optional_weights(pipeline: Pipeline, X: list[list[float]], y: list[int], use_sample_weight: bool) -> Pipeline:
    fitted = clone(pipeline)
    if use_sample_weight:
        sample_weight = compute_sample_weight(class_weight="balanced", y=y)
        fitted.fit(X, y, classifier__sample_weight=sample_weight)
    else:
        fitted.fit(X, y)
    return fitted


def _predict_probabilities(pipeline: Pipeline, X: list[list[float]]) -> list[float]:
    return pipeline.predict_proba(X)[:, 1].tolist()


def _select_threshold(labels: list[int], probabilities: list[float], grid_size: int) -> tuple[float, float]:
    candidates = [0.2 + (0.6 * index / (grid_size - 1)) for index in range(grid_size)]
    best_threshold = 0.5
    best_f1 = -1.0
    for threshold in candidates:
        score = f1_score(labels, [1 if p >= threshold else 0 for p in probabilities], zero_division=0)
        if score > best_f1:
            best_threshold = threshold
            best_f1 = score
    return round(best_threshold, 6), round(float(best_f1), 6)


def train_churn_model(config: ChurnTrainingConfig) -> dict[str, object]:
    rows, training_source = _load_training_rows(config)
    if len(rows) < 25:
        raise ValueError("At least 25 rows are required to train the improved churn model.")

    features, labels, groups = _extract_matrix(rows)
    label_counts = Counter(labels)
    if len(label_counts) < 2:
        raise ValueError("Training requires both churn classes to be present in the input dataset.")

    outer_cv = StratifiedGroupKFold(
        n_splits=min(config.holdout_folds, len(set(groups))),
        shuffle=True,
        random_state=config.random_state,
    )
    train_indices, test_indices = next(outer_cv.split(features, labels, groups))

    X_train = [features[index] for index in train_indices]
    y_train = [labels[index] for index in train_indices]
    groups_train = [groups[index] for index in train_indices]
    X_test = [features[index] for index in test_indices]
    y_test = [labels[index] for index in test_indices]
    holdout_customer_ids = sorted({groups[index] for index in test_indices})

    inner_cv = StratifiedGroupKFold(
        n_splits=min(config.cv_folds, len(set(groups_train))),
        shuffle=True,
        random_state=config.random_state,
    )

    candidate_results: list[dict[str, object]] = []
    winning_spec: dict[str, object] | None = None
    winning_params: dict[str, object] | None = None
    winning_score: tuple[float, float] | None = None

    for spec in _candidate_specs(config.random_state):
        best_result: dict[str, object] | None = None
        for params in ParameterGrid(spec["grid"]):
            fold_aucs: list[float] = []
            fold_f1s: list[float] = []
            for fold_train_idx, fold_val_idx in inner_cv.split(X_train, y_train, groups_train):
                X_fold_train = [X_train[index] for index in fold_train_idx]
                y_fold_train = [y_train[index] for index in fold_train_idx]
                X_fold_val = [X_train[index] for index in fold_val_idx]
                y_fold_val = [y_train[index] for index in fold_val_idx]

                pipeline = spec["builder"](params)
                fitted = _fit_with_optional_weights(pipeline, X_fold_train, y_fold_train, bool(spec["uses_sample_weight"]))
                probabilities = _predict_probabilities(fitted, X_fold_val)
                fold_aucs.append(roc_auc_score(y_fold_val, probabilities))
                fold_f1s.append(f1_score(y_fold_val, [1 if p >= 0.5 else 0 for p in probabilities], zero_division=0))

            result = {
                "model_name": spec["name"],
                "params": params,
                "cv_mean_roc_auc": round(sum(fold_aucs) / len(fold_aucs), 6),
                "cv_mean_f1_at_0_5": round(sum(fold_f1s) / len(fold_f1s), 6),
            }
            if best_result is None or (
                result["cv_mean_roc_auc"],
                result["cv_mean_f1_at_0_5"],
            ) > (
                best_result["cv_mean_roc_auc"],
                best_result["cv_mean_f1_at_0_5"],
            ):
                best_result = result

        assert best_result is not None
        candidate_results.append(best_result)
        if winning_score is None or (
            best_result["cv_mean_roc_auc"],
            best_result["cv_mean_f1_at_0_5"],
        ) > winning_score:
            winning_spec = spec
            winning_params = dict(best_result["params"])
            winning_score = (
                best_result["cv_mean_roc_auc"],
                best_result["cv_mean_f1_at_0_5"],
            )

    assert winning_spec is not None and winning_params is not None

    oof_probabilities = [0.0] * len(X_train)
    for fold_train_idx, fold_val_idx in inner_cv.split(X_train, y_train, groups_train):
        X_fold_train = [X_train[index] for index in fold_train_idx]
        y_fold_train = [y_train[index] for index in fold_train_idx]
        X_fold_val = [X_train[index] for index in fold_val_idx]

        pipeline = winning_spec["builder"](winning_params)
        fitted = _fit_with_optional_weights(pipeline, X_fold_train, y_fold_train, bool(winning_spec["uses_sample_weight"]))
        probabilities = _predict_probabilities(fitted, X_fold_val)
        for local_index, probability in zip(fold_val_idx, probabilities, strict=False):
            oof_probabilities[local_index] = probability

    best_threshold, best_threshold_f1 = _select_threshold(y_train, oof_probabilities, config.threshold_grid_size)

    final_pipeline = winning_spec["builder"](winning_params)
    fitted_pipeline = _fit_with_optional_weights(final_pipeline, X_train, y_train, bool(winning_spec["uses_sample_weight"]))
    test_probabilities = _predict_probabilities(fitted_pipeline, X_test)

    holdout_metrics = _metric_summary(y_test, test_probabilities, best_threshold)
    baseline_probability = sum(y_train) / len(y_train)
    majority_baseline_accuracy = round(max(Counter(y_test).values()) / len(y_test), 6)
    baseline_metrics = _metric_summary(y_test, [baseline_probability] * len(y_test), 1.0)

    permutation = permutation_importance(
        fitted_pipeline,
        X_test,
        y_test,
        n_repeats=10,
        random_state=config.random_state,
        scoring="roc_auc",
    )
    top_features = sorted(
        (
            {
                "feature": feature_name,
                "importance": round(float(importance), 6),
            }
            for feature_name, importance in zip(NUMERIC_FEATURE_COLUMNS, permutation.importances_mean, strict=False)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )[:5]

    config.output_dir.mkdir(parents=True, exist_ok=True)
    artifact_payload = {
        "pipeline": fitted_pipeline,
        "feature_columns": NUMERIC_FEATURE_COLUMNS,
        "label_column": "churn_label",
        "sklearn_version": sklearn.__version__,
        "model_name": winning_spec["name"],
        "decision_threshold": best_threshold,
        "holdout_customer_ids": holdout_customer_ids,
        "training_source": training_source,
        "raw_input_dir": str(config.raw_input_dir or _infer_raw_input_dir(config.input_path) or ""),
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
            "raw_input_dir": str(config.raw_input_dir) if config.raw_input_dir else None,
        },
        "data_source": training_source,
        "dataset": {
            "row_count": len(rows),
            "train_row_count": len(train_indices),
            "test_row_count": len(test_indices),
            "train_customers": len(set(groups_train)),
            "test_customers": len(set(holdout_customer_ids)),
            "label_distribution": {str(key): value for key, value in sorted(label_counts.items())},
        },
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
        "model_selection": {
            "candidates": candidate_results,
            "selected_model": winning_spec["name"],
            "selected_params": winning_params,
            "selected_threshold": best_threshold,
            "selected_threshold_cv_f1": best_threshold_f1,
        },
        "holdout_metrics": holdout_metrics,
        "baselines": {
            "majority_class_accuracy": majority_baseline_accuracy,
            "probability_prior": round(float(baseline_probability), 6),
            "always_negative_metrics": baseline_metrics,
        },
        "top_features": top_features,
    }
    metadata_path = config.output_dir / "training_summary.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def _parse_args() -> ChurnTrainingConfig:
    parser = argparse.ArgumentParser(
        description="Train the RetailIQ churn classifier with grouped holdout evaluation.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=Path("data/processed/features/sample_check/customer_churn_features.csv"),
        help="Path to the customer churn feature CSV used for serving and as a fallback training source.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/artifacts/churn_model"),
        help="Directory where the serialized model and training summary will be written.",
    )
    parser.add_argument(
        "--raw-input-dir",
        type=Path,
        default=None,
        help="Optional raw synthetic directory used to build rolling training examples.",
    )
    parser.add_argument("--random-state", type=int, default=42, help="Random seed for splitting and model fitting.")
    parser.add_argument("--holdout-folds", type=int, default=5, help="Number of grouped stratified folds used to derive the untouched test set.")
    parser.add_argument("--cv-folds", type=int, default=4, help="Number of grouped stratified folds used for model selection on the training split.")
    parser.add_argument("--threshold-grid-size", type=int, default=31, help="Number of candidate probability thresholds scanned on out-of-fold training predictions.")
    parser.add_argument("--anchor-step-days", type=int, default=1, help="Spacing between rolling anchor dates when raw_input_dir is available.")
    args = parser.parse_args()
    return ChurnTrainingConfig(
        input_path=args.input_path,
        output_dir=args.output_dir,
        raw_input_dir=args.raw_input_dir,
        random_state=args.random_state,
        holdout_folds=args.holdout_folds,
        cv_folds=args.cv_folds,
        threshold_grid_size=args.threshold_grid_size,
        anchor_step_days=args.anchor_step_days,
    )


def main() -> None:
    config = _parse_args()
    metadata = train_churn_model(config)
    print(
        json.dumps(
            {
                "artifact_path": metadata["artifact_path"],
                "selected_model": metadata["model_selection"]["selected_model"],
                "selected_threshold": metadata["model_selection"]["selected_threshold"],
                "holdout_accuracy": metadata["holdout_metrics"]["accuracy"],
                "holdout_f1_score": metadata["holdout_metrics"]["f1_score"],
                "holdout_roc_auc": metadata["holdout_metrics"]["roc_auc"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
