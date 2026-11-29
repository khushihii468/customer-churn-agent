from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from retailiq_api.db.session import get_db_session
from retailiq_api.models import ChurnPrediction, ScoringRun

router = APIRouter()


@router.get("/db")
def database_healthcheck(session: Session = Depends(get_db_session)) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - operational branch
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc

    return {"database": "up"}


@router.get("/ready")
def readiness(session: Session = Depends(get_db_session)) -> dict[str, str]:
    try:
        prediction = session.scalar(
            select(ChurnPrediction.customer_id)
            .join(ScoringRun, ScoringRun.scoring_run_id == ChurnPrediction.scoring_run_id)
            .where(ScoringRun.run_kind == "historical_demo", ScoringRun.data_source == "uci_online_retail_ii")
            .limit(1)
        )
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Scoring data is unavailable.") from error
    if prediction is None:
        raise HTTPException(status_code=503, detail="Historical scoring runs have not been imported.")
    return {"status": "ready"}
