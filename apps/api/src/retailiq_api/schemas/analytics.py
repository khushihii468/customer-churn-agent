from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ScoringRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scoring_run_id: int
    data_source: Literal["uci_online_retail_ii"]
    run_kind: Literal["historical_demo"]
    as_of: date
    model_name: str
    model_version: str
    horizon_days: int


class DashboardSummaryResponse(BaseModel):
    run: ScoringRunResponse | None = None
    customer_count: int = 0
    average_risk_score: float | None = None
    highest_risk_score: float | None = None


class RankedCustomer(BaseModel):
    rank: int
    customer_id: int
    source_customer_id: str
    risk_score: float


class RankedCustomersResponse(BaseModel):
    run_id: int
    page: int
    page_size: int
    total: int
    customers: list[RankedCustomer]


class BehaviorFeatures(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recency_days: int
    frequency_90d: int
    monetary_90d_gbp: float
    mean_purchase_gap_180d: float | None
    recency_gap_ratio: float | None
    frequency_change_90d: int
    spend_change_90d_gbp: float


class CustomerRiskResponse(BaseModel):
    run_id: int
    customer_id: int
    source_customer_id: str
    risk_score: float
    features: BehaviorFeatures
    shap_base_value: float
    shap_contributions: dict[str, float]
