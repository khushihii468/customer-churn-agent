from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import ParameterGrid, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.training.windowed_datasets import WindowedDatasetConfig, build_windowed_demand_rows


NUMERIC_FEATURE_COLUMNS = [
    "category_id",
    "launch_age_days",
    "units_sold_last_30d",
    "units_sold_last_14d",
    "units_sold_last_7d",
    "orders_with_product_last_30d",
    "orders_with_product_last_7d",
    "revenue_last_30d",
    "revenue_last_7d",
    "average_sold_price_last_30d",
    "average_discount_pct_last_30d",
    "average_margin_last_30d",
    "inventory_on_hand_mean_last_7d",
    "inventory_reserved_mean_last_7d",
    "inventory_on_hand_latest",
    "inventory_reserved_latest",
    "inventory_reserved_share_last_7d",
    "stock_to_sales_ratio_last_30d",
    "competitor_price_gap_mean_last_7d",
    "competitor_price_gap_latest",
    "base_price",
    "average_daily_units_last_30d",
]


@dataclass(frozen=True)
class DemandTrainingConfig:
    input_path: Path
    output_dir: Path
    raw_input_dir: Path | None = None
    random_state: int = 42
    test_anchor_fraction: float = 0.2
    cv_splits: int = 4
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


def _load_training_rows(config: DemandTrainingConfig) -> tuple[list[dict[str, object]], str]:
    raw_input_dir = config.raw_input_dir or _infer_raw_input_dir(config.input_path)
    if raw_input_dir and (raw_input_dir / "manifest.json").exists():
        rows = build_windowed_demand_rows(
            WindowedDatasetConfig(
                raw_input_dir=raw_input_dir,
                anchor_step_days=config.anchor_step_days,
            )
        )
        return rows, "windowed_raw"

    rows = _read_rows(config.input_path)
    return rows, "feature_csv"


def _extract_matrix(rows: list[dict[str, object]]) -> tuple[list[list[float]], list[float]]:
    features: list[list[float]] = []
    targets: list[float] = []
    for row in rows:
        features.append([float(row[column]) for column in NUMERIC_FEATURE_COLUMNS])
        targets.append(float(row["future_units_next_7d"]))
    return features, targets


def _ridge_pipeline(*, alpha: float) -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("regressor", Ridge(alpha=alpha)),
        ]
    )


def _rf_pipeline(*, n_estimators: int, max_depth: int | None, min_samples_leaf: int, random_state: int) -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    min_samples_leaf=min_samples_leaf,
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
                "regressor",
                HistGradientBoostingRegressor(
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
            "name": "ridge",
            "grid": {"alpha": [0.1, 1.0, 5.0, 10.0]},
            "builder": lambda params: _ridge_pipeline(alpha=params["alpha"]),
        },
        {
            "name": "random_forest",
            "grid": {
                "n_estimators": [200, 400],
                "max_depth": [4, 8, None],
                "min_samples_leaf": [1, 3],
            },
            "builder": lambda params: _rf_pipeline(
                n_estimators=params["n_estimators"],
                max_depth=params["max_depth"],
                min_samples_leaf=params["min_samples_leaf"],
                random_state=random_state,
            ),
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
        },
    ]


def _rmse(actual: list[float], predicted: list[float]) -> float:
    return math.sqrt(mean_squared_error(actual, predicted))


def _metric_summary(actual: list[float], predicted: list[float]) -> dict[str, float]:
    return {
        "mae": round(float(mean_absolute_error(actual, predicted)), 6),
        "rmse": round(float(_rmse(actual, predicted)), 6),
        "r2": round(float(r2_score(actual, predicted)), 6),
    }


def _split_by_anchor(rows: list[dict[str, object]], test_anchor_fraction: float) -> tuple[list[dict[str, object]], list[dict[str, object]], list[str], list[str]]:
    ordered_anchors = sorted({str(row["anchor_ts"]) for row in rows})
    test_anchor_count = max(1, math.ceil(len(ordered_anchors) * test_anchor_fraction))
    train_anchors = ordered_anchors[:-test_anchor_count]
    test_anchors = ordered_anchors[-test_anchor_count:]
    if not train_anchors:
        raise ValueError("Not enough anchor dates to keep a separate untouched test set.")

    train_rows = [row for row in rows if str(row["anchor_ts"]) in train_anchors]
    test_rows = [row for row in rows if str(row["anchor_ts"]) in test_anchors]
    return train_rows, test_rows, train_anchors, test_anchors


def train_demand_model(config: DemandTrainingConfig) -> dict[str, object]:
    rows, training_source = _load_training_rows(config)
    if len(rows) < 40:
        raise ValueError("At least 40 rows are required to train the improved demand model.")

    train_rows, test_rows, train_anchors, test_anchors = _split_by_anchor(rows, config.test_anchor_fraction)
    X_train, y_train = _extract_matrix(train_rows)
    X_test, y_test = _extract_matrix(test_rows)

    cv_splits = min(config.cv_splits, max(2, len(train_anchors) - 1))
    time_cv = TimeSeriesSplit(n_splits=cv_splits)

    candidate_results: list[dict[str, object]] = []
    winning_spec: dict[str, object] | None = None
    winning_params: dict[str, object] | None = None
    winning_rmse: float | None = None

    for spec in _candidate_specs(config.random_state):
        best_result: dict[str, object] | None = None
        for params in ParameterGrid(spec["grid"]):
            fold_maes: list[float] = []
            fold_rmses: list[float] = []
            for fold_train_idx, fold_val_idx in time_cv.split(X_train):
                X_fold_train = [X_train[index] for index in fold_train_idx]
                y_fold_train = [y_train[index] for index in fold_train_idx]
                X_fold_val = [X_train[index] for index in fold_val_idx]
                y_fold_val = [y_train[index] for index in fold_val_idx]

                pipeline = spec["builder"](params)
                fitted = clone(pipeline)
                fitted.fit(X_fold_train, y_fold_train)
                predictions = fitted.predict(X_fold_val).tolist()
                fold_maes.append(mean_absolute_error(y_fold_val, predictions))
                fold_rmses.append(_rmse(y_fold_val, predictions))

            result = {
                "model_name": spec["name"],
                "params": params,
                "cv_mean_mae": round(sum(fold_maes) / len(fold_maes), 6),
                "cv_mean_rmse": round(sum(fold_rmses) / len(fold_rmses), 6),
            }
            if best_result is None or result["cv_mean_rmse"] < best_result["cv_mean_rmse"]:
                best_result = result

        assert best_result is not None
        candidate_results.append(best_result)
        if winning_rmse is None or best_result["cv_mean_rmse"] < winning_rmse:
            winning_spec = spec
            winning_params = dict(best_result["params"])
            winning_rmse = float(best_result["cv_mean_rmse"])

    assert winning_spec is not None and winning_params is not None

    final_pipeline = winning_spec["builder"](winning_params)
    fitted_pipeline = clone(final_pipeline)
    fitted_pipeline.fit(X_train, y_train)
    train_predictions = fitted_pipeline.predict(X_train).tolist()
    test_predictions = fitted_pipeline.predict(X_test).tolist()

    mean_baseline_value = sum(y_train) / len(y_train)
    mean_baseline_predictions = [mean_baseline_value] * len(y_test)
    last_value_predictions = [float(row["units_sold_last_7d"]) for row in test_rows]
    moving_average_predictions = [float(row["average_daily_units_last_30d"]) * 7 for row in test_rows]

    baselines = {
        "mean_baseline": {
            "value": round(float(mean_baseline_value), 6),
            **_metric_summary(y_test, mean_baseline_predictions),
        },
        "last_value_baseline": _metric_summary(y_test, last_value_predictions),
        "moving_average_baseline": _metric_summary(y_test, moving_average_predictions),
    }

    permutation = permutation_importance(
        fitted_pipeline,
        X_test,
        y_test,
        n_repeats=10,
        random_state=config.random_state,
        scoring="neg_root_mean_squared_error",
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
        "target_column": "future_units_next_7d",
        "sklearn_version": sklearn.__version__,
        "model_name": winning_spec["name"],
        "training_source": training_source,
        "raw_input_dir": str(config.raw_input_dir or _infer_raw_input_dir(config.input_path) or ""),
        "test_anchor_ts": test_anchors,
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
            "raw_input_dir": str(config.raw_input_dir) if config.raw_input_dir else None,
        },
        "data_source": training_source,
        "dataset": {
            "row_count": len(rows),
            "train_row_count": len(train_rows),
            "test_row_count": len(test_rows),
            "train_anchor_count": len(train_anchors),
            "test_anchor_count": len(test_anchors),
            "target_min": min(float(row["future_units_next_7d"]) for row in rows),
            "target_max": max(float(row["future_units_next_7d"]) for row in rows),
            "target_mean": round(sum(float(row["future_units_next_7d"]) for row in rows) / len(rows), 6),
        },
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
        "model_selection": {
            "candidates": candidate_results,
            "selected_model": winning_spec["name"],
            "selected_params": winning_params,
        },
        "training_metrics": {
            **{f"train_{key}": value for key, value in _metric_summary(y_train, train_predictions).items()},
            **{f"test_{key}": value for key, value in _metric_summary(y_test, test_predictions).items()},
        },
        "baselines": baselines,
        "top_features": top_features,
    }
    metadata_path = config.output_dir / "training_summary.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def _parse_args() -> DemandTrainingConfig:
    parser = argparse.ArgumentParser(
        description="Train the RetailIQ demand regressor with time-based holdout evaluation.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=Path("data/processed/features/sample_check/product_demand_features.csv"),
        help="Path to the product demand feature CSV used for serving and as a fallback training source.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/artifacts/demand_model"),
        help="Directory where the serialized model and training summary will be written.",
    )
    parser.add_argument(
        "--raw-input-dir",
        type=Path,
        default=None,
        help="Optional raw synthetic directory used to build rolling time-based training examples.",
    )
    parser.add_argument("--random-state", type=int, default=42, help="Random seed for repeatable model fitting.")
    parser.add_argument("--test-anchor-fraction", type=float, default=0.2, help="Fraction of the latest anchor dates reserved as the untouched test set.")
    parser.add_argument("--cv-splits", type=int, default=4, help="Number of forward-chaining cross-validation splits on the training anchors.")
    parser.add_argument("--anchor-step-days", type=int, default=1, help="Spacing between rolling anchor dates when raw_input_dir is available.")
    args = parser.parse_args()
    return DemandTrainingConfig(
        input_path=args.input_path,
        output_dir=args.output_dir,
        raw_input_dir=args.raw_input_dir,
        random_state=args.random_state,
        test_anchor_fraction=args.test_anchor_fraction,
        cv_splits=args.cv_splits,
        anchor_step_days=args.anchor_step_days,
    )


def main() -> None:
    config = _parse_args()
    metadata = train_demand_model(config)
    print(
        json.dumps(
            {
                "artifact_path": metadata["artifact_path"],
                "selected_model": metadata["model_selection"]["selected_model"],
                "test_mae": metadata["training_metrics"]["test_mae"],
                "test_rmse": metadata["training_metrics"]["test_rmse"],
                "test_r2": metadata["training_metrics"]["test_r2"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
