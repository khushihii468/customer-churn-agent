from __future__ import annotations

import csv
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from retailiq_api.core.config import Settings
from retailiq_api.import_churn_batch import FEATURES, SOURCE, frozen_model_version, import_batch, read_batch
from retailiq_api.models import ChurnPrediction, Customer, ScoringRun


def prediction(customer="12347", as_of="2011-07-01", contribution=0.125, **overrides):
    row = {
        "customer_id": customer, "as_of": as_of, "recency_days": 22, "frequency_90d": 2,
        "monetary_90d_gbp": 1018.77, "mean_purchase_gap_180d": "", "recency_gap_ratio": "",
        "frequency_change_90d": -1, "spend_change_90d_gbp": -20.5,
        "churn_probability": 0.375 + contribution, "shap_base_value": 0.375,
        **{f"shap_{feature}": 0 for feature in FEATURES}, "shap_recency_days": contribution,
    }
    return {**row, **overrides}


@pytest.fixture
def files(tmp_path):
    model = tmp_path / "model.joblib"
    model.write_bytes(b"test identity only; no model deserialization")

    def write(*rows):
        batch = tmp_path / "batch.csv"
        with batch.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return batch, model

    return write


def test_database_settings_preserve_special_password_characters():
    settings = Settings(postgres_host="db", postgres_password="local@sample%value")
    assert settings.database_url.host == "db"
    assert settings.database_url.password == "local@sample%value"


def test_settings_read_the_postgres_password_file(tmp_path):
    secret = tmp_path / "database-password"
    secret.write_text("test-only secret\n", encoding="utf-8")
    settings = Settings(postgres_password="unused-test-value", postgres_password_file=secret)
    assert settings.database_url.password == "test-only secret"


def test_gzip_import_verifies_the_uncompressed_prediction_digest(files, tmp_path):
    batch, model = files(prediction())
    compressed = tmp_path / "batch.csv.gz"
    manifest = tmp_path / "manifest.json"
    expected_model = hashlib.sha256(model.read_bytes()).hexdigest()
    manifest.write_text(json.dumps({
        "model_sha256": expected_model,
        "predictions_sha256": hashlib.sha256(batch.read_bytes()).hexdigest(),
    }), encoding="utf-8")
    compressed.write_bytes(gzip.compress(batch.read_bytes()))
    assert frozen_model_version(compressed, manifest) == expected_model
    assert read_batch(compressed) == read_batch(batch)

    compressed.write_bytes(gzip.compress(b"changed predictions"))
    with pytest.raises(ValueError, match="does not match"):
        frozen_model_version(compressed, manifest)


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        ([prediction(), prediction()], "Duplicate customer"),
        ([prediction(churn_probability=0.7)], "do not add up"),
        ([prediction(mean_purchase_gap_180d=25)], "both cadence values"),
    ],
)
def test_invalid_csv_is_rejected(files, rows, match):
    batch, _ = files(*rows)
    with pytest.raises(ValueError, match=match):
        read_batch(batch)


def test_migrates_and_imports_each_snapshot_once(database, files):
    rows = [prediction(), prediction("12348", contribution=0.25), prediction(as_of="2011-08-01")]
    with Session(database) as session:
        assert import_batch(session, *files(*rows)) == {
            "runs_created": 2, "runs_unchanged": 0, "predictions_inserted": 3,
        }
        assert import_batch(session, *files(*reversed(rows))) == {
            "runs_created": 0, "runs_unchanged": 2, "predictions_inserted": 0,
        }
        legacy = session.get(Customer, 12347)
        assert legacy.email == "legacy@example.test"
        assert legacy.source is None
        imported = session.scalar(select(Customer).filter_by(source=SOURCE, source_customer_id="12347"))
        assert imported.customer_id != legacy.customer_id
        assert imported.email is None
        assert session.scalar(select(func.count()).select_from(Customer)) == 3
        assert session.scalar(select(func.count()).select_from(ScoringRun)) == 2
        assert session.scalar(select(func.count()).select_from(ChurnPrediction)) == 3

        july = session.scalar(select(ScoringRun).where(ScoringRun.as_of == date(2011, 7, 1)))
        assert july.run_kind == "historical_demo"
        assert july.model_name == "random_forest"
        assert july.horizon_days == 90
        ranked = session.scalars(select(ChurnPrediction).filter_by(scoring_run_id=july.scoring_run_id)
                                 .order_by(ChurnPrediction.risk_score.desc())).all()
        assert [row.risk_score for row in ranked] == [0.625, 0.5]
        assert ranked[1].customer_id == imported.customer_id
        assert ranked[1].frequency_change_90d == -1
        assert ranked[1].mean_purchase_gap_180d is None
        assert ranked[1].shap_contributions["recency_days"] == 0.125


def test_mismatched_run_rolls_back_new_snapshot(database, files):
    with Session(database) as session:
        import_batch(session, *files(prediction(as_of="2011-08-01")))
        with pytest.raises(ValueError, match="different prediction data"):
            import_batch(session, *files(prediction("12348"), prediction(as_of="2011-08-01", contribution=0.25)))
        assert session.scalar(select(func.count()).select_from(ScoringRun)) == 1
        assert session.scalar(select(func.count()).select_from(ChurnPrediction)) == 1
        assert session.scalar(select(func.count()).select_from(Customer).where(Customer.source == SOURCE)) == 1


def test_prediction_write_failure_rolls_back_customers_and_runs(database, files):
    with Session(database) as session:
        file_pair = files(prediction(), prediction("12348", as_of="2011-08-01", frequency_change_90d=2**31))
        with pytest.raises(DataError):
            import_batch(session, *file_pair)
        assert session.scalar(select(func.count()).select_from(ScoringRun)) == 0
        assert session.scalar(select(func.count()).select_from(ChurnPrediction)) == 0
        assert session.scalar(select(func.count()).select_from(Customer)) == 1  # The legacy row.


def test_uci_run_cannot_be_marked_live(database):
    with pytest.raises(IntegrityError), Session(database) as session, session.begin():
        session.execute(insert(ScoringRun).values(
            data_source=SOURCE, run_kind="live", as_of=date(2011, 7, 1), model_name="random_forest",
            model_version="0" * 64, horizon_days=90, payload_sha256="0" * 64,
        ))


def test_two_concurrent_imports_create_only_one_run(database, files):
    file_pair = files(prediction())
    barrier = Barrier(2, timeout=5)

    def load():
        with Session(database) as session:
            barrier.wait()
            return import_batch(session, *file_pair)

    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(load) for _ in range(2)]
        results = [job.result(timeout=15) for job in futures]
    assert sorted(result["runs_created"] for result in results) == [0, 1]
    assert sum(result["predictions_inserted"] for result in results) == 1


def test_database_rejects_duplicate_customer_prediction(database, files):
    with Session(database) as session:
        import_batch(session, *files(prediction()))
        with pytest.raises(IntegrityError), session.begin():
            session.execute(text("INSERT INTO churn_predictions SELECT * FROM churn_predictions"))
