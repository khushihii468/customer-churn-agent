from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from retailiq_api.db.session import get_db_session
from retailiq_api.schemas.analytics import (
    CustomerRiskResponse,
    DashboardSummaryResponse,
    RankedCustomersResponse,
    ScoringRunResponse,
)
from retailiq_api.services.analytics_service import AnalyticsService

router = APIRouter()
logger = logging.getLogger(__name__)


def get_analytics_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> Iterator[AnalyticsService]:
    try:
        yield AnalyticsService(session)
    except DBAPIError as error:
        logger.exception("Failed to read historical scoring data")
        raise HTTPException(status_code=503, detail="Historical scoring data is unavailable.") from error


Analytics = Annotated[AnalyticsService, Depends(get_analytics_service)]
RunId = Annotated[int, Query(ge=1, le=2_147_483_647)]
OptionalRunId = Annotated[int | None, Query(ge=1, le=2_147_483_647)]


def require_run(analytics: AnalyticsService, run_id: int) -> None:
    if analytics.find_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Historical scoring run not found.")


@router.get("/scoring-runs", response_model=list[ScoringRunResponse])
def scoring_runs(analytics: Analytics) -> list[ScoringRunResponse]:
    return analytics.list_runs()


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(analytics: Analytics, run_id: OptionalRunId = None) -> DashboardSummaryResponse:
    run = analytics.find_run(run_id)
    if run is None:
        if run_id is not None:
            raise HTTPException(status_code=404, detail="Historical scoring run not found.")
        return DashboardSummaryResponse()
    return analytics.summarize(run)


@router.get("/customers", response_model=RankedCustomersResponse)
def ranked_customers(
    analytics: Analytics,
    run_id: RunId,
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RankedCustomersResponse:
    require_run(analytics, run_id)
    return analytics.ranked_customers(run_id, page, page_size)


@router.get("/customers/{customer_id}/risk", response_model=CustomerRiskResponse)
def customer_risk(
    customer_id: Annotated[int, Path(ge=1, le=2_147_483_647)],
    run_id: RunId,
    analytics: Analytics,
) -> CustomerRiskResponse:
    require_run(analytics, run_id)
    detail = analytics.customer_risk(run_id, customer_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Customer has no score in this historical run.")
    return detail
