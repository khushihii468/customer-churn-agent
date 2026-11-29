from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from retailiq_api.db.session import get_db_session
from retailiq_api.main import app
from retailiq_api.models import ChurnPrediction, Customer, ScoringRun

API = "/api/v1"
SOURCE = "uci_online_retail_ii"


@pytest.fixture
def client(database, monkeypatch):
    def sessions():
        with Session(database) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db_session, sessions)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def history(database):
    with Session(database) as session, session.begin():
        july = ScoringRun(
            data_source=SOURCE, run_kind="historical_demo", as_of=date(2011, 7, 1),
            model_name="random_forest", horizon_days=90, model_version="a" * 64, payload_sha256="b" * 64,
        )
        september = ScoringRun(
            data_source=SOURCE, run_kind="historical_demo", as_of=date(2011, 9, 1),
            model_name="random_forest", horizon_days=90, model_version="a" * 64, payload_sha256="c" * 64,
        )
        live = ScoringRun(
            data_source="shop", run_kind="live", as_of=date(2026, 11, 29),
            model_name="random_forest", horizon_days=90, model_version="a" * 64, payload_sha256="d" * 64,
        )
        customers = [Customer(source=SOURCE, source_customer_id=str(12347 + index)) for index in range(3)]
        session.add_all([july, september, live, *customers])
        session.flush()
        for run, customer, score in [
            (july, customers[0], 0.6),
            (september, customers[2], 0.2),
            (september, customers[1], 0.8),
            (september, customers[0], 0.8),
        ]:
            session.add(ChurnPrediction(
                scoring_run_id=run.scoring_run_id, customer_id=customer.customer_id, risk_score=score,
                recency_days=35, frequency_90d=2, monetary_90d_gbp=105.5,
                frequency_change_90d=-2, spend_change_90d_gbp=-94.5,
                shap_base_value=0.4, shap_contributions=dict(
                    recency_days=score - 0.4 + 0.1, frequency_90d=-0.1, monetary_90d_gbp=0.0,
                    mean_purchase_gap_180d=0.0, recency_gap_ratio=0.0,
                    frequency_change_90d=0.0, spend_change_90d_gbp=0.0,
                ),
            ))
        return july.scoring_run_id, september.scoring_run_id, live.scoring_run_id, [
            customer.customer_id for customer in customers
        ]


def test_runs_and_summary_use_only_historical_uci_data(client, history):
    july, september, live, _ = history
    response = client.get(API + "/scoring-runs")
    assert response.status_code == 200
    assert [run["scoring_run_id"] for run in response.json()] == [september, july]
    assert all(run["run_kind"] == "historical_demo" for run in response.json())
    assert client.get(API + "/health/ready").json() == {"status": "ready"}

    summary = client.get(API + "/dashboard/summary").json()
    assert summary["run"]["scoring_run_id"] == september
    assert summary["customer_count"] == 3
    assert summary["average_risk_score"] == pytest.approx(0.6)
    assert summary["highest_risk_score"] == 0.8
    assert client.get(API + "/dashboard/summary", params={"run_id": july}).json()["customer_count"] == 1
    assert client.get(API + "/dashboard/summary", params={"run_id": live}).status_code == 404


def test_pagination_uses_stable_global_ranks(client, history):
    _, september, _, customer_ids = history
    received = []
    for page in (1, 2, 3, 4):
        response = client.get(API + "/customers", params={"run_id": september, "page": page, "page_size": 1})
        assert response.status_code == 200
        payload = response.json()
        assert (payload["run_id"], payload["total"], payload["page"]) == (september, 3, page)
        received.extend((row["rank"], row["customer_id"]) for row in payload["customers"])
    assert received == list(enumerate(customer_ids, start=1))


def test_explanation_contains_only_the_requested_snapshot(client, history):
    july, september, _, customer_ids = history
    first, second, _ = customer_ids
    response = client.get(API + f"/customers/{first}/risk", params={"run_id": september})
    assert response.status_code == 200
    detail = response.json()
    assert detail["source_customer_id"] == "12347"
    assert detail["risk_score"] == 0.8
    assert detail["features"]["mean_purchase_gap_180d"] is None
    assert detail["features"]["frequency_change_90d"] == -2
    assert set(detail["features"]) == set(detail["shap_contributions"])
    assert len(detail["features"]) == 7
    assert detail["shap_contributions"]["frequency_90d"] < 0
    assert detail["shap_base_value"] + sum(detail["shap_contributions"].values()) == pytest.approx(0.8)

    assert client.get(API + f"/customers/{first}/risk", params={"run_id": july}).json()["risk_score"] == 0.6
    assert client.get(API + f"/customers/{second}/risk", params={"run_id": july}).status_code == 404


def test_no_import_yet_and_missing_run(client):
    assert client.get(API + "/scoring-runs").json() == []
    assert client.get(API + "/health/ready").status_code == 503
    assert client.get(API + "/dashboard/summary").json() == {
        "run": None, "customer_count": 0, "average_risk_score": None, "highest_risk_score": None,
    }
    response = client.get(API + "/customers", params={"run_id": 88})
    assert response.status_code == 404


def test_invalid_query_and_removed_routes():
    with TestClient(app) as client:
        assert client.get(API + "/customers").status_code == 422
        assert client.get(API + "/customers", params={"run_id": 1, "page_size": 101}).status_code == 422
        assert client.get(API + "/dashboard/summary", params={"run_id": -1}).status_code == 422
        assert client.get(API + "/pricing/recommendations").status_code == 404
        assert client.get(API + "/products/8/demand-explanation").status_code == 404


def test_database_failure_returns_a_safe_503(monkeypatch):
    class UnavailableSession:
        def scalars(self, _query):
            raise OperationalError(None, None, RuntimeError("internal connection information"))

    monkeypatch.setitem(app.dependency_overrides, get_db_session, UnavailableSession)
    with TestClient(app) as client:
        response = client.get(API + "/scoring-runs")
    assert response.status_code == 503
    assert response.json() == {"detail": "Historical scoring data is unavailable."}
