from __future__ import annotations

from pydantic import BaseModel

from retailiq_api.schemas.explainability import ExplanationFactor


class CustomerRiskReason(BaseModel):
    label: str
    value: float | int
    feature: str | None = None
    direction: str | None = None
    impact_score: float | None = None


class CustomerRiskResponse(BaseModel):
    customer_id: int
    churn_probability: float
    risk_level: str
    top_reasons: list[CustomerRiskReason]
    recommended_actions: list[str]


class PricingRecommendationResponse(BaseModel):
    customer_id: int
    product_id: int
    category_id: int
    churn_probability: float
    predicted_units_next_7d: float
    available_inventory_units: int
    inventory_cover_days: float
    base_price: float
    avg_competitor_price: float
    competitor_gap_pct: float
    recommended_discount_pct: float
    recommended_price: float
    reasons: list[str]
    demand_explanations: list[ExplanationFactor] = []


class DashboardMetric(BaseModel):
    label: str
    value: float | int


class DashboardCustomerRiskItem(BaseModel):
    customer_id: int
    churn_probability: float
    risk_level: str


class DashboardPricingItem(BaseModel):
    customer_id: int
    product_id: int
    recommended_discount_pct: float
    recommended_price: float
    churn_probability: float


class DashboardSummaryResponse(BaseModel):
    metrics: list[DashboardMetric]
    top_at_risk_customers: list[DashboardCustomerRiskItem]
    top_pricing_opportunities: list[DashboardPricingItem]
