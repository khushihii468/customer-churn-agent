from __future__ import annotations

from pydantic import BaseModel


class ExplanationFactor(BaseModel):
    feature: str
    label: str
    feature_value: float
    shap_value: float
    direction: str
    impact_score: float


class ProductDemandExplanationResponse(BaseModel):
    product_id: int
    prediction: float
    top_factors: list[ExplanationFactor]
