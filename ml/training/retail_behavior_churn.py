"""Compare purchase-behavior features in a purged, rolling churn backtest."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import xgboost
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.explainability.retail_churn_shap import explain_predictions
from ml.features.retail_behavior import CADENCE, TREND, build_behavior_snapshot
from ml.features.retail_rfm import PREDICTION_DAYS, build_rfm_dataset
from ml.training.retail_churn import FEATURES, LABEL, SEED, choose_threshold, describe_split, evaluate_scores


DATA_DIR = Path("data/processed/online_retail_ii")
PRIOR_BATCH = Path("ml/artifacts/retail_rfm_churn/batch_predictions.csv")
OUTPUT_DIR = Path("ml/artifacts/retail_churn_behavior")
DEVELOPMENT_ORIGINS = ["2011-02-01", "2011-03-01", "2011-04-01"]
HISTORICAL_ORIGIN = "2011-07-01"
CAPACITY = 200
MIN_AP_LIFT = 0.005
FEATURE_SETS = {"rfm": FEATURES, "cadence": FEATURES + CADENCE, "trend": FEATURES + TREND,
                "cadence_and_trend": FEATURES + CADENCE + TREND}
SETTINGS = {"logistic_regression": [0.1, 1.0], "random_forest": [4, 8], "xgboost": [2, 3]}


@dataclass(frozen=True)
class Candidate:
    family: str
    feature_set: str
    setting: float | int


def make_model(candidate: Candidate) -> Pipeline:
    if candidate.family == "logistic_regression":
        classifier = LogisticRegression(C=candidate.setting, max_iter=1000, random_state=SEED)
    elif candidate.family == "random_forest":
        classifier = RandomForestClassifier(
            n_estimators=100, max_depth=candidate.setting, min_samples_leaf=20, random_state=SEED,
        )
    else:
        classifier = XGBClassifier(
            objective="binary:logistic", eval_metric="logloss", n_estimators=100,
            max_depth=candidate.setting, learning_rate=0.05, min_child_weight=10,
            random_state=SEED, n_jobs=1, tree_method="hist",
        )
    return Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler() if candidate.family == "logistic_regression" else "passthrough"),
        ("classifier", classifier),
    ])


def mature_rows(rows: pd.DataFrame, origin: pd.Timestamp) -> pd.DataFrame:
    """Labels ending exactly at the origin are already complete."""
    return rows.loc[rows["as_of"] + pd.Timedelta(days=PREDICTION_DAYS) <= origin]


def inner_folds(available: pd.DataFrame) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    folds = []
    for date, validation in available.groupby("as_of", sort=True):
        train = mature_rows(available, date)
        if train["as_of"].nunique() >= 2 and train[LABEL].nunique() == validation[LABEL].nunique() == 2:
            folds.append((train, validation))
    if len(folds) < 2:
        raise ValueError("Need at least two mature inner validation dates with both classes.")
    return folds[-3:]


def select_candidates(available: pd.DataFrame) -> tuple[dict, dict, list, list]:
    folds = inner_folds(available)
    results = []
    for family, settings in SETTINGS.items():
        for feature_set, columns in FEATURE_SETS.items():
            for setting in settings:
                candidate = Candidate(family, feature_set, setting)
                labels, scores, fold_aps = [], [], []
                for train, validation in folds:
                    model = make_model(candidate).fit(train[columns], train[LABEL])
                    probability = model.predict_proba(validation[columns])[:, 1]
                    labels.append(validation[LABEL])
                    scores.append(probability)
                    fold_aps.append(average_precision_score(validation[LABEL], probability))
                results.append({
                    "candidate": candidate,
                    "mean_validation_ap": float(np.mean(fold_aps)),
                    "fold_ap": fold_aps,
                    "threshold": choose_threshold(pd.concat(labels), np.concatenate(scores)),
                })

    def order(result: dict) -> tuple[float, int]:
        return result["mean_validation_ap"], -len(FEATURE_SETS[result["candidate"].feature_set])

    family_winners = {}
    for family in SETTINGS:
        options = [result for result in results if result["candidate"].family == family]
        rfm = max((result for result in options if result["candidate"].feature_set == "rfm"), key=order)
        best = max(options, key=order)
        family_winners[family] = best if best["mean_validation_ap"] - rfm["mean_validation_ap"] >= MIN_AP_LIFT else rfm
    winner = max(family_winners.values(), key=order)
    matched = Candidate(winner["candidate"].family, "rfm", winner["candidate"].setting)
    matched_rfm = next(result for result in results if result["candidate"] == matched)
    return {**family_winners, "matched_rfm": matched_rfm}, winner, results, folds


def calibration(labels: np.ndarray, probability: np.ndarray) -> dict:
    bins = []
    groups = np.minimum((probability * 5).astype(int), 4)
    for group in range(5):
        mask = groups == group
        count = int(mask.sum())
        bins.append({
            "lower": group / 5, "upper": (group + 1) / 5, "rows": count,
            "mean_probability": float(probability[mask].mean()) if count else None,
            "observed_rate": float(labels[mask].mean()) if count else None,
        })
    return {
        "brier": brier_score_loss(labels, probability),
        "log_loss": log_loss(labels, probability, labels=[0, 1]),
        "mean_probability": float(probability.mean()),
        "observed_rate": float(labels.mean()),
        "bins": bins,
    }


def review_and_evaluate(
    rows: pd.DataFrame, scores: np.ndarray, probability: np.ndarray, threshold: float,
) -> dict:
    metrics = evaluate_scores(rows[LABEL], scores, threshold)
    ranked = rows[["as_of", "customer_id", LABEL]].assign(score=scores).sort_values(
        ["as_of", "score", "customer_id"], ascending=[True, False, True],
    )
    review = []
    for date, snapshot in ranked.groupby("as_of", sort=True):
        top = snapshot.head(CAPACITY)
        review.append({"as_of": date.date().isoformat(), "reviewed": len(top),
                       "positives": int(top[LABEL].sum()), "precision": float(top[LABEL].mean())})
    metrics["review"] = {"capacity_per_snapshot": CAPACITY, "by_snapshot": review,
                         "mean_precision": float(np.mean([day["precision"] for day in review]))}
    metrics["calibration"] = calibration(rows[LABEL].to_numpy(), probability)
    return metrics


def evaluate_origin(rows: pd.DataFrame, origin: pd.Timestamp, evaluation: pd.DataFrame) -> tuple[dict, Pipeline]:
    available = mature_rows(rows, origin)
    chosen, winner, grid, folds = select_candidates(available)
    models, metrics = {}, {}
    for name, result in chosen.items():
        candidate = result["candidate"]
        columns = FEATURE_SETS[candidate.feature_set]
        if candidate not in models:
            models[candidate] = make_model(candidate).fit(available[columns], available[LABEL])
        probability = models[candidate].predict_proba(evaluation[columns])[:, 1]
        metrics[name] = review_and_evaluate(evaluation, probability, probability, result["threshold"])

    # The recency rule ranks in days. A training-only risk mapping supplies probabilities for calibration metrics.
    recency_column = ["recency_days"]
    validation = pd.concat([fold[1] for fold in folds])
    baseline_cutoff = choose_threshold(validation[LABEL], validation["recency_days"].to_numpy())
    baseline_map = Pipeline([("scale", StandardScaler()), ("classifier", LogisticRegression(random_state=SEED))])
    baseline_map.fit(available[recency_column], available[LABEL])
    risk = baseline_map.predict_proba(evaluation[recency_column])[:, 1]
    metrics["recency_baseline"] = review_and_evaluate(evaluation, evaluation["recency_days"].to_numpy(), risk, baseline_cutoff)

    report = {
        "origin": origin.date().isoformat(),
        "fit": describe_split(available),
        "evaluation": describe_split(evaluation),
        "inner_folds": [{"train": describe_split(train), "validation": describe_split(valid)} for train, valid in folds],
        "grid": [{**result, "candidate": asdict(result["candidate"])} for result in grid],
        "chosen": {name: {**result, "candidate": asdict(result["candidate"])} for name, result in chosen.items()},
        "winner": {**winner, "candidate": asdict(winner["candidate"])},
        "metrics": metrics,
    }
    return report, models[winner["candidate"]]


def load_behavior_rows(data_dir: Path) -> pd.DataFrame:
    invoices = pd.read_csv(data_dir / "purchase_invoices.csv", dtype={"customer_id": "string"}, parse_dates=["invoice_date"])
    source = json.loads((data_dir / "dataset_summary.json").read_text(encoding="utf-8"))["features"]
    rows = build_rfm_dataset(
        invoices, pd.Timestamp(source["coverage_start_inclusive"]), pd.Timestamp(source["coverage_end_exclusive"]),
        snapshot_builder=build_behavior_snapshot,
    )
    return rows.sort_values(["as_of", "customer_id"], ignore_index=True)


def evaluate_prior_batch(evaluation: pd.DataFrame, prior_path: Path) -> dict:
    prior = pd.read_csv(prior_path, dtype={"customer_id": "string"}, parse_dates=["as_of"], float_precision="round_trip")
    joined = evaluation.merge(prior[["customer_id", "as_of", "actual_churn", "churn_probability", "predicted_churn"]],
                              on=["customer_id", "as_of"], how="left", validate="one_to_one")
    if not joined[LABEL].eq(joined["actual_churn"]).all():
        raise ValueError("The earlier RFM batch does not match the historical comparison rows and labels.")
    probability = joined["churn_probability"].to_numpy()
    prior_report = json.loads(prior_path.with_name("evaluation.json").read_text(encoding="utf-8"))
    threshold = prior_report["selection"]["threshold"]
    if not joined["predicted_churn"].eq(probability >= threshold).all():
        raise ValueError("The earlier RFM batch and evaluation cutoff disagree.")
    return review_and_evaluate(joined, probability, probability, threshold)


def run(data_dir: Path, prior_path: Path, output: Path) -> dict:
    rows = load_behavior_rows(data_dir)
    development = []
    for date in DEVELOPMENT_ORIGINS:
        origin = pd.Timestamp(date)
        result, _ = evaluate_origin(rows, origin, rows.loc[rows["as_of"].eq(origin)])
        development.append(result)

    # Freeze one model at July 1 and apply it to the three already-inspected historical dates.
    origin = pd.Timestamp(HISTORICAL_ORIGIN)
    historical = rows.loc[rows["as_of"].ge(origin)].reset_index(drop=True)
    comparison, model = evaluate_origin(rows, origin, historical)
    comparison["metrics"]["phase2_frozen_rfm"] = evaluate_prior_batch(historical, prior_path)
    winner = comparison["winner"]
    columns = FEATURE_SETS[winner["candidate"]["feature_set"]]
    fit_rows = mature_rows(rows, origin)
    reference = fit_rows[columns].sample(n=min(100, len(fit_rows)), random_state=SEED)
    features = historical[columns]
    probability = model.predict_proba(features)[:, 1]
    explanations, verification = explain_predictions(model, features, reference)
    batch = historical[["customer_id", "as_of", LABEL, *columns]].copy()
    batch["churn_probability"] = probability
    batch["predicted_churn"] = (probability >= winner["threshold"]).astype(int)
    batch = pd.concat([batch, explanations], axis=1)

    report = {"historical_comparison_previously_inspected": True, "minimum_validation_ap_lift": MIN_AP_LIFT,
              "feature_sets": FEATURE_SETS, "development_backtests": development,
              "historical_comparison": comparison, "shap": verification, "xgboost_version": xgboost.__version__}
    output.mkdir(parents=True, exist_ok=True)
    rows.to_csv(output / "behavior_features.csv", index=False)
    batch.to_csv(output / "batch_predictions.csv", index=False)
    joblib.dump({"pipeline": model, "selection": winner, "features": columns, "reference": reference}, output / "churn_model.joblib")
    (output / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--prior-batch", type=Path, default=PRIOR_BATCH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    report = run(args.data_dir, args.prior_batch, args.output_dir)
    print(f"Selected {report['historical_comparison']['winner']['candidate']} and wrote results to {args.output_dir}")


if __name__ == "__main__":
    main()
