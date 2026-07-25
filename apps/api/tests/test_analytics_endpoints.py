from __future__ import annotations

from fastapi.testclient import TestClient

from retailiq_api.main import app
from retailiq_api.services.analytics_service import get_analytics_service


client = TestClient(app)


def test_dashboard_summary_endpoint() -> None:
    response = client.get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["metrics"]) == 4
    assert len(payload["top_at_risk_customers"]) > 0
    assert len(payload["top_pricing_opportunities"]) > 0


def test_customer_risk_endpoint() -> None:
    response = client.get("/api/v1/customers/17/risk")

    assert response.status_code == 200
    payload = response.json()
    assert payload["customer_id"] == 17
    assert payload["risk_level"] in {"low", "medium", "high"}
    assert len(payload["top_reasons"]) >= 1
    assert "feature" in payload["top_reasons"][0]


def test_pricing_recommendation_detail_endpoint() -> None:
    response = client.get("/api/v1/pricing/recommendations/17/8")

    assert response.status_code == 200
    payload = response.json()
    assert payload["customer_id"] == 17
    assert payload["product_id"] == 8
    assert len(payload["reasons"]) >= 1
    assert len(payload["demand_explanations"]) >= 1


def test_pricing_recommendation_list_endpoint_filters_by_customer() -> None:
    response = client.get("/api/v1/pricing/recommendations", params={"customer_id": 17, "limit": 3})

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 3
    assert all(item["customer_id"] == 17 for item in payload)


def test_product_demand_explanation_endpoint() -> None:
    response = client.get("/api/v1/products/8/demand-explanation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["product_id"] == 8
    assert len(payload["top_factors"]) >= 1


def test_customer_risk_not_found() -> None:
    response = client.get("/api/v1/customers/999999/risk")

    assert response.status_code == 404


def test_pricing_recommendation_not_found() -> None:
    response = client.get("/api/v1/pricing/recommendations/999999/999999")

    assert response.status_code == 404


def test_dashboard_summary_returns_503_when_artifact_missing() -> None:
    class MissingArtifactService:
        def get_dashboard_summary(self) -> dict[str, object]:
            raise FileNotFoundError("Required analytics artifact is missing: test artifact")

    app.dependency_overrides[get_analytics_service] = MissingArtifactService
    try:
        response = client.get("/api/v1/dashboard/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert "missing" in response.json()["detail"].lower()
