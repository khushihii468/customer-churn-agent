"""Import frozen Online Retail II churn rankings into PostgreSQL."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import re
from datetime import date
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from retailiq_api.db.session import SessionLocal
from retailiq_api.models import ChurnPrediction, Customer, ScoringRun


SOURCE = "uci_online_retail_ii"
RUN_KIND = "historical_demo"
MODEL = "random_forest"
HORIZON_DAYS = 90
INTEGER_FEATURES = ("recency_days", "frequency_90d", "frequency_change_90d")
AMOUNT_FEATURES = ("monetary_90d_gbp", "spend_change_90d_gbp")
CADENCE_FEATURES = ("mean_purchase_gap_180d", "recency_gap_ratio")
FEATURES = INTEGER_FEATURES + AMOUNT_FEATURES + CADENCE_FEATURES
REQUIRED_COLUMNS = {
    "customer_id", "as_of", "churn_probability", "shap_base_value",
    *FEATURES, *(f"shap_{feature}" for feature in FEATURES),
}


def finite_number(value: str, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite.")
    return number


def open_predictions(path: Path) -> BinaryIO:
    return gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb")


def read_batch(path: Path) -> dict[date, dict[str, dict]]:
    batches: dict[date, dict[str, dict]] = {}
    with io.TextIOWrapper(open_predictions(path), newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        if len(columns) != len(set(columns)) or not REQUIRED_COLUMNS.issubset(columns):
            raise ValueError("Expected distinct columns for the frozen Random Forest scores and SHAP values.")

        for line, row in enumerate(reader, start=2):
            try:
                if None in row or None in row.values():
                    raise ValueError("Unexpected number of columns.")
                as_of = date.fromisoformat(row["as_of"])
                external_id = row["customer_id"].strip()
                if not (external_id.isascii() and external_id.isdecimal() and len(external_id) <= 64):
                    raise ValueError("Expected a numeric Online Retail II customer identifier.")

                features = {name: int(row[name]) for name in INTEGER_FEATURES}
                features.update({name: finite_number(row[name], name) for name in AMOUNT_FEATURES})
                gap, ratio = (
                    finite_number(row[name], name) if row[name].strip() else None
                    for name in CADENCE_FEATURES
                )
                if (gap is None) != (ratio is None) or (gap is not None and (gap <= 0 or ratio < 0)):
                    raise ValueError("Supply both cadence values with a positive gap, or leave both blank.")
                features.update(zip(CADENCE_FEATURES, (gap, ratio), strict=True))
                if any(features[name] < 0 for name in ("recency_days", "frequency_90d", "monetary_90d_gbp")):
                    raise ValueError("Recency, frequency and spend must be nonnegative.")

                risk_score = finite_number(row["churn_probability"], "churn_probability")
                base_value = finite_number(row["shap_base_value"], "shap_base_value")
                contributions = {
                    name: finite_number(row[f"shap_{name}"], f"shap_{name}") for name in FEATURES
                }
                if not (0 <= risk_score <= 1 and 0 <= base_value <= 1):
                    raise ValueError("Risk and the Random Forest SHAP base must be between zero and one.")
                if not math.isclose(base_value + sum(contributions.values()), risk_score, rel_tol=0, abs_tol=1e-6):
                    raise ValueError("SHAP base and contributions do not add up to the risk score.")

                snapshot = batches.setdefault(as_of, {})
                if external_id in snapshot:
                    raise ValueError(f"Duplicate customer {external_id} within snapshot {as_of}.")
                snapshot[external_id] = {
                    **features, "risk_score": risk_score, "shap_base_value": base_value,
                    "shap_contributions": contributions,
                }
            except ValueError as error:
                raise ValueError(f"CSV line {line}: {error}") from error

    if not batches:
        raise ValueError("The prediction batch contains no rows.")
    return batches


def frozen_model_version(path: Path, manifest_path: Path) -> str:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Expected a manifest with model and prediction SHA-256 values.")
    model_digest = manifest.get("model_sha256")
    prediction_digest = manifest.get("predictions_sha256")
    for digest in (model_digest, prediction_digest):
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("The manifest must contain valid model and prediction SHA-256 values.")
    with open_predictions(path) as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != prediction_digest:
            raise ValueError("The prediction file does not match the manifest SHA-256.")
    return model_digest


def import_batch(
    session: Session, path: Path, model_path: Path | None = None, *, manifest_path: Path | None = None,
) -> dict[str, int]:
    if model_path is not None and manifest_path is None:
        with model_path.open("rb") as model:
            model_version = hashlib.file_digest(model, "sha256").hexdigest()
    elif manifest_path is not None and model_path is None:
        model_version = frozen_model_version(path, manifest_path)
    else:
        raise ValueError("Supply either the model or the frozen batch manifest.")
    batches = read_batch(path)

    pending = []
    customers = Customer.__table__
    runs = ScoringRun.__table__
    predictions = ChurnPrediction.__table__
    with session.begin():
        # Claim dates before inserting customers. Every importer acquires keys in the same order.
        for as_of, snapshot in sorted(batches.items()):
            canonical_rows = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
            digest = hashlib.sha256(canonical_rows.encode()).hexdigest()
            identity = dict(data_source=SOURCE, run_kind=RUN_KIND, as_of=as_of, model_version=model_version)
            run_id = session.scalar(
                insert(runs).values(**identity, model_name=MODEL, horizon_days=HORIZON_DAYS, payload_sha256=digest)
                .on_conflict_do_nothing(constraint="uq_scoring_run")
                .returning(runs.c.scoring_run_id)
            )
            if run_id is not None:
                pending.append((run_id, snapshot))
            elif session.scalar(select(runs.c.payload_sha256).filter_by(**identity)) != digest:
                raise ValueError(f"A run for {as_of} already exists with different prediction data.")

        external_ids = sorted({external_id for _, snapshot in pending for external_id in snapshot})
        if external_ids:
            session.execute(
                insert(customers).on_conflict_do_nothing(constraint="uq_customers_source_id"),
                [{"source": SOURCE, "source_customer_id": external_id} for external_id in external_ids],
            )
            customer_ids = dict(session.execute(
                select(customers.c.source_customer_id, customers.c.customer_id).where(
                    customers.c.source == SOURCE, customers.c.source_customer_id.in_(external_ids),
                )
            ).tuples().all())
            for run_id, snapshot in pending:
                session.execute(insert(predictions), [
                    dict(values, scoring_run_id=run_id, customer_id=customer_ids[external_id])
                    for external_id, values in snapshot.items()
                ])

    return {
        "runs_created": len(pending), "runs_unchanged": len(batches) - len(pending),
        "predictions_inserted": sum(len(snapshot) for _, snapshot in pending),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", required=True, type=Path, help="Frozen Random Forest prediction CSV")
    version = parser.add_mutually_exclusive_group(required=True)
    version.add_argument("--model", type=Path, help="Matching artifact used for its SHA-256 only")
    version.add_argument("--manifest", type=Path, help="Matching model and prediction SHA-256 values")
    args = parser.parse_args()
    try:
        with SessionLocal() as session:
            result = import_batch(session, args.predictions, args.model, manifest_path=args.manifest)
    except (OSError, ValueError, EOFError) as error:
        parser.exit(1, f"Import failed: {error}\n")
    except SQLAlchemyError as error:
        parser.exit(1, f"Database import failed ({type(error).__name__}). Verify PostgreSQL and Alembic migrations.\n")
    print(json.dumps({"run_kind": RUN_KIND, **result}))


if __name__ == "__main__":
    main()
