"""Train and evaluate churn classifiers on dated UCI Online Retail II RFM snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import shap
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.explainability.retail_churn_shap import explain_predictions
from ml.features.retail_rfm import PREDICTION_DAYS


FEATURES = ["recency_days", "frequency_90d", "monetary_90d_gbp"]
LABEL = "churn_label"
SEED = 42
DEFAULT_INPUT = Path("data/processed/online_retail_ii/customer_rfm.csv")
DEFAULT_OUTPUT = Path("ml/artifacts/retail_rfm_churn")
VALIDATION_START = "2011-03-01"
TEST_START = "2011-07-01"


def read_features(path: Path) -> pd.DataFrame:
    rows = pd.read_csv(path, dtype={"customer_id": "string"})
    required = ["customer_id", "as_of", *FEATURES, LABEL]
    missing = set(required) - set(rows.columns)
    if missing:
        raise ValueError(f"The feature CSV is missing columns: {sorted(missing)}")

    rows = rows[required].copy()
    rows["as_of"] = pd.to_datetime(rows["as_of"], format="%Y-%m-%d")
    if rows.isna().any().any() or rows.duplicated(["customer_id", "as_of"]).any():
        raise ValueError("Feature rows must be complete and unique per customer and snapshot.")
    values = rows[FEATURES].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any() or not rows[LABEL].isin([0, 1]).all():
        raise ValueError("Expected finite nonnegative RFM features and binary churn labels.")
    rows[FEATURES] = rows[FEATURES].apply(pd.to_numeric)
    return rows.sort_values(["as_of", "customer_id"], ignore_index=True)


def split_by_date(rows: pd.DataFrame, validation_start: pd.Timestamp, test_start: pd.Timestamp) -> dict:
    if validation_start >= test_start:
        raise ValueError("Validation must start before the test period.")

    dates = rows["as_of"]
    label_end = dates + pd.Timedelta(days=PREDICTION_DAYS)
    # A label ending on the new period's first date is safe because its end is exclusive.
    train = dates.lt(validation_start) & label_end.le(validation_start)
    validation = dates.ge(validation_start) & dates.lt(test_start) & label_end.le(test_start)
    test = dates.ge(test_start)
    splits = {
        "train": rows.loc[train],
        "validation": rows.loc[validation],
        "test": rows.loc[test],
        "excluded": rows.loc[~(train | validation | test)],
    }
    for name in ("train", "validation", "test"):
        if splits[name][LABEL].nunique() != 2:
            raise ValueError(f"The {name} split needs both churn classes after excluding overlapping labels.")
    return splits


def choose_threshold(labels: pd.Series, scores: np.ndarray) -> float:
    """Maximize validation F1 and prefer the higher threshold in an exact tie."""
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    # The curve's last point has no threshold.
    total = precision[:-1] + recall[:-1]
    f1 = np.divide(2 * precision[:-1] * recall[:-1], total, out=np.zeros_like(total), where=total > 0)
    return float(thresholds[np.flatnonzero(f1 == f1.max())[-1]])


def evaluate_scores(labels: pd.Series, scores: np.ndarray, threshold: float) -> dict:
    predicted = scores >= threshold
    return {
        "threshold": threshold,
        "accuracy": accuracy_score(labels, predicted),
        "precision": precision_score(labels, predicted, zero_division=0),
        "recall": recall_score(labels, predicted, zero_division=0),
        "f1": f1_score(labels, predicted, zero_division=0),
        "roc_auc": roc_auc_score(labels, scores),
        "average_precision": average_precision_score(labels, scores),
        "confusion_matrix": confusion_matrix(labels, predicted, labels=[0, 1]).tolist(),
    }


def score_candidates(models: dict, rows: pd.DataFrame) -> dict[str, np.ndarray]:
    scores = {"recency_baseline": rows["recency_days"].to_numpy()}
    for name, pipeline in models.items():
        scores[name] = pipeline.predict_proba(rows[FEATURES])[:, 1]
    return scores


def fit_and_select(train: pd.DataFrame, validation: pd.DataFrame) -> tuple[dict, dict, str]:
    models = {
        "logistic_regression": Pipeline([
            ("scale", StandardScaler()),
            ("classifier", LogisticRegression(random_state=SEED)),
        ]),
        "random_forest": Pipeline([
            ("preprocess", "passthrough"),
            ("classifier", RandomForestClassifier(
                n_estimators=100, max_depth=8, min_samples_leaf=20, random_state=SEED,
            )),
        ]),
    }
    for pipeline in models.values():
        pipeline.fit(train[FEATURES], train[LABEL])

    results = {}
    for name, scores in score_candidates(models, validation).items():
        threshold = choose_threshold(validation[LABEL], scores)
        results[name] = evaluate_scores(validation[LABEL], scores, threshold)

    # The baseline is a reference rule. Prefer logistic regression in an exact model tie.
    selected = max(models, key=lambda name: results[name]["average_precision"])
    return models, results, selected


def describe_split(rows: pd.DataFrame) -> dict:
    dates = rows["as_of"].drop_duplicates().sort_values()
    positives = int(rows[LABEL].sum())
    return {
        "snapshot_dates": dates.dt.date.astype(str).tolist(),
        "last_label_end_exclusive": (
            (dates.iloc[-1] + pd.Timedelta(days=PREDICTION_DAYS)).date().isoformat() if len(dates) else None
        ),
        "rows": len(rows),
        "distinct_customers": int(rows["customer_id"].nunique()),
        "positives": positives,
        "negatives": len(rows) - positives,
        "positive_rate": positives / len(rows) if len(rows) else None,
    }


def train_and_export(
    input_path: Path, output_dir: Path,
    validation_start: str = VALIDATION_START, test_start: str = TEST_START,
) -> dict:
    rows = read_features(input_path)
    splits = split_by_date(rows, pd.Timestamp(validation_start), pd.Timestamp(test_start))
    train, validation, test = splits["train"], splits["validation"], splits["test"]
    models, validation_results, selected = fit_and_select(train, validation)
    model = models[selected]
    threshold = validation_results[selected]["threshold"]

    # The test set is scored after the choice of model and thresholds is fixed.
    test_scores = score_candidates(models, test)
    test_results = {
        name: evaluate_scores(test[LABEL], scores, validation_results[name]["threshold"])
        for name, scores in test_scores.items()
    }

    reference = train[FEATURES].sample(n=min(100, len(train)), random_state=SEED)
    explanations, shap_report = explain_predictions(model, test[FEATURES], reference)
    batch = test.reset_index(drop=True).rename(columns={LABEL: "actual_churn"})
    batch["churn_probability"] = test_scores[selected]
    batch["predicted_churn"] = (test_scores[selected] >= threshold).astype(int)
    batch = pd.concat([batch, explanations], axis=1)

    with input_path.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    versions = {
        "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
        "sklearn": sklearn.__version__, "joblib": joblib.__version__, "shap": shap.__version__,
    }
    report = {
        "input_sha256": checksum,
        "versions": versions,
        "features": FEATURES,
        "horizon_days": PREDICTION_DAYS,
        "validation_start": validation_start,
        "test_start": test_start,
        "splits": {name: describe_split(split) for name, split in splits.items()},
        "selection": {
            "model_rule": "maximum validation average precision",
            "threshold_rule": "maximum validation F1, higher threshold in a tie",
            "model": selected,
            "threshold": threshold,
        },
        "validation": validation_results,
        "test": test_results,
        "confusion_matrix_layout": [["TN", "FP"], ["FN", "TP"]],
        "batch_scope": "held-out test snapshots",
        "shap": shap_report,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "pipeline": model, "model_name": selected, "threshold": threshold,
        "features": FEATURES, "horizon_days": PREDICTION_DAYS,
        "training_reference": reference, "input_sha256": checksum, "versions": versions,
    }, output_dir / "churn_model.joblib")
    (output_dir / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    batch.to_csv(output_dir / "batch_predictions.csv", index=False)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--validation-start", default=VALIDATION_START, help="First validation date (YYYY-MM-DD)")
    parser.add_argument("--test-start", default=TEST_START, help="First test date (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        report = train_and_export(args.input, args.output_dir, args.validation_start, args.test_start)
    except (FileNotFoundError, ValueError) as error:
        parser.exit(status=1, message=f"{error}\n")
    print(f"Selected {report['selection']['model']} and wrote results to {args.output_dir}")


if __name__ == "__main__":
    main()
