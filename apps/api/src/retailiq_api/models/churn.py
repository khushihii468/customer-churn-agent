from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint, Date, DateTime, Double, ForeignKey, Index, String, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from retailiq_api.db.base import Base


class ScoringRun(Base):
    __tablename__ = "scoring_runs"
    __table_args__ = (
        UniqueConstraint("data_source", "run_kind", "as_of", "model_version", name="uq_scoring_run"),
        CheckConstraint("run_kind IN ('historical_demo', 'live')", name="ck_scoring_run_kind"),
        CheckConstraint(
            "data_source <> 'uci_online_retail_ii' OR run_kind = 'historical_demo'",
            name="ck_uci_is_historical",
        ),
        CheckConstraint("horizon_days > 0", name="ck_scoring_run_horizon"),
    )

    scoring_run_id: Mapped[int] = mapped_column(primary_key=True)
    data_source: Mapped[str] = mapped_column(String(64))
    run_kind: Mapped[str] = mapped_column(String(20))
    as_of: Mapped[date] = mapped_column(Date)
    model_name: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(64))
    horizon_days: Mapped[int]
    payload_sha256: Mapped[str] = mapped_column(String(64))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChurnPrediction(Base):
    __tablename__ = "churn_predictions"
    __table_args__ = (
        CheckConstraint("risk_score BETWEEN 0 AND 1", name="ck_churn_risk_score"),
        CheckConstraint("shap_base_value BETWEEN 0 AND 1", name="ck_churn_shap_base"),
        CheckConstraint(
            "recency_days >= 0 AND frequency_90d >= 0 AND monetary_90d_gbp >= 0",
            name="ck_churn_rfm_nonnegative",
        ),
        CheckConstraint(
            "(mean_purchase_gap_180d IS NULL AND recency_gap_ratio IS NULL) OR "
            "(mean_purchase_gap_180d IS NOT NULL AND recency_gap_ratio IS NOT NULL "
            "AND mean_purchase_gap_180d > 0 AND recency_gap_ratio >= 0)",
            name="ck_churn_cadence",
        ),
    )

    scoring_run_id: Mapped[int] = mapped_column(ForeignKey("scoring_runs.scoring_run_id"), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), primary_key=True)
    recency_days: Mapped[int]
    frequency_90d: Mapped[int]
    monetary_90d_gbp: Mapped[float] = mapped_column(Double)
    mean_purchase_gap_180d: Mapped[float | None] = mapped_column(Double)
    recency_gap_ratio: Mapped[float | None] = mapped_column(Double)
    frequency_change_90d: Mapped[int]
    spend_change_90d_gbp: Mapped[float] = mapped_column(Double)
    risk_score: Mapped[float] = mapped_column(Double)
    shap_base_value: Mapped[float] = mapped_column(Double)
    shap_contributions: Mapped[dict[str, float]] = mapped_column(JSONB)


Index(
    "ix_churn_predictions_run_rank",
    ChurnPrediction.scoring_run_id, ChurnPrediction.risk_score.desc(), ChurnPrediction.customer_id,
)
