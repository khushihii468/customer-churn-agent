from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from retailiq_api.schemas.analytics import (
    CustomerRiskResponse,
    DashboardSummaryResponse,
    PricingRecommendationResponse,
)
from retailiq_api.schemas.explainability import ProductDemandExplanationResponse
from retailiq_api.services.analytics_service import AnalyticsService, get_analytics_service

router = APIRouter()


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> DashboardSummaryResponse:
    try:
        return DashboardSummaryResponse.model_validate(analytics_service.get_dashboard_summary())
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("/customers/{customer_id}/risk", response_model=CustomerRiskResponse)
def customer_risk(
    customer_id: int,
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> CustomerRiskResponse:
    try:
        risk = analytics_service.get_customer_risk(customer_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if risk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer risk record not found.")
    return CustomerRiskResponse.model_validate(risk)


@router.get(
    "/pricing/recommendations",
    response_model=list[PricingRecommendationResponse],
)
def list_pricing_recommendations(
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> list[PricingRecommendationResponse]:
    try:
        recommendations = analytics_service.list_pricing_recommendations(customer_id=customer_id, limit=limit)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return [PricingRecommendationResponse.model_validate(item) for item in recommendations]


@router.get(
    "/pricing/recommendations/{customer_id}/{product_id}",
    response_model=PricingRecommendationResponse,
)
def pricing_recommendation_detail(
    customer_id: int,
    product_id: int,
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> PricingRecommendationResponse:
    try:
        recommendation = analytics_service.get_pricing_recommendation(customer_id=customer_id, product_id=product_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if recommendation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pricing recommendation not found.")
    return PricingRecommendationResponse.model_validate(recommendation)


@router.get(
    "/products/{product_id}/demand-explanation",
    response_model=ProductDemandExplanationResponse,
)
def product_demand_explanation(
    product_id: int,
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> ProductDemandExplanationResponse:
    try:
        explanation = analytics_service.get_product_demand_explanation(product_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if explanation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demand explanation not found.")
    return ProductDemandExplanationResponse.model_validate(explanation)
