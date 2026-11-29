"""Read historical UCI risk rankings from published PostgreSQL scoring runs."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from retailiq_api.models import ChurnPrediction, Customer, ScoringRun
from retailiq_api.schemas.analytics import (
    BehaviorFeatures,
    CustomerRiskResponse,
    DashboardSummaryResponse,
    RankedCustomer,
    RankedCustomersResponse,
    ScoringRunResponse,
)


class AnalyticsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _historical_runs(self):
        return select(ScoringRun).where(
            ScoringRun.data_source == "uci_online_retail_ii",
            ScoringRun.run_kind == "historical_demo",
        ).order_by(ScoringRun.as_of.desc(), ScoringRun.scoring_run_id.desc())

    def list_runs(self) -> list[ScoringRunResponse]:
        return [
            ScoringRunResponse.model_validate(run)
            for run in self.session.scalars(self._historical_runs())
        ]

    def find_run(self, run_id: int | None) -> ScoringRun | None:
        runs = self._historical_runs()
        if run_id is not None:
            runs = runs.where(ScoringRun.scoring_run_id == run_id)
        return self.session.scalar(runs.limit(1))

    def summarize(self, run: ScoringRun) -> DashboardSummaryResponse:
        count, average, highest = self.session.execute(
            select(
                func.count(),
                func.avg(ChurnPrediction.risk_score),
                func.max(ChurnPrediction.risk_score),
            ).where(ChurnPrediction.scoring_run_id == run.scoring_run_id)
        ).one()
        return DashboardSummaryResponse(
            run=ScoringRunResponse.model_validate(run),
            customer_count=count,
            average_risk_score=average,
            highest_risk_score=highest,
        )

    def ranked_customers(self, run_id: int, page: int, page_size: int) -> RankedCustomersResponse:
        offset = (page - 1) * page_size
        rows = self.session.execute(
            select(ChurnPrediction.customer_id, Customer.source_customer_id, ChurnPrediction.risk_score)
            .join(Customer, Customer.customer_id == ChurnPrediction.customer_id)
            .where(ChurnPrediction.scoring_run_id == run_id)
            .order_by(ChurnPrediction.risk_score.desc(), ChurnPrediction.customer_id)
            .offset(offset)
            .limit(page_size)
        )
        total = self.session.scalar(
            select(func.count()).select_from(ChurnPrediction).where(ChurnPrediction.scoring_run_id == run_id)
        )
        return RankedCustomersResponse(
            run_id=run_id, page=page, page_size=page_size, total=total,
            customers=[
                RankedCustomer(
                    rank=rank, customer_id=customer_id, source_customer_id=source_id, risk_score=score,
                )
                for rank, (customer_id, source_id, score) in enumerate(rows, start=offset + 1)
            ],
        )

    def customer_risk(self, run_id: int, customer_id: int) -> CustomerRiskResponse | None:
        row = self.session.execute(
            select(ChurnPrediction, Customer.source_customer_id)
            .join(Customer, Customer.customer_id == ChurnPrediction.customer_id)
            .where(
                ChurnPrediction.scoring_run_id == run_id,
                ChurnPrediction.customer_id == customer_id,
            )
        ).one_or_none()
        if row is None:
            return None

        prediction, source_id = row
        return CustomerRiskResponse(
            run_id=run_id, customer_id=customer_id, source_customer_id=source_id,
            risk_score=prediction.risk_score,
            features=BehaviorFeatures.model_validate(prediction),
            shap_base_value=prediction.shap_base_value,
            shap_contributions=prediction.shap_contributions,
        )
