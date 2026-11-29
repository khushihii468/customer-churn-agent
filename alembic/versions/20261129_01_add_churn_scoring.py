"""Add customer source identities and dated churn scores.

Revision ID: 20261129_01
Revises: 20260714_01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261129_01"
down_revision = "20260714_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("source", sa.String(64)))
    op.add_column("customers", sa.Column("source_customer_id", sa.String(64)))
    op.alter_column("customers", "email", existing_type=sa.String(255), nullable=True)
    op.create_unique_constraint("uq_customers_source_id", "customers", ["source", "source_customer_id"])
    op.create_check_constraint("ck_customers_source_pair", "customers", "(source IS NULL) = (source_customer_id IS NULL)")
    op.create_check_constraint("ck_customers_identity", "customers", "email IS NOT NULL OR source IS NOT NULL")

    op.create_table(
        "scoring_runs",
        sa.Column("scoring_run_id", sa.Integer(), primary_key=True),
        sa.Column("data_source", sa.String(64), nullable=False),
        sa.Column("run_kind", sa.String(20), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("data_source", "run_kind", "as_of", "model_version", name="uq_scoring_run"),
        sa.CheckConstraint("run_kind IN ('historical_demo', 'live')", name="ck_scoring_run_kind"),
        sa.CheckConstraint(
            "data_source <> 'uci_online_retail_ii' OR run_kind = 'historical_demo'",
            name="ck_uci_is_historical",
        ),
        sa.CheckConstraint("horizon_days > 0", name="ck_scoring_run_horizon"),
    )
    op.create_table(
        "churn_predictions",
        sa.Column("scoring_run_id", sa.Integer(), sa.ForeignKey("scoring_runs.scoring_run_id"), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.customer_id"), primary_key=True),
        sa.Column("recency_days", sa.Integer(), nullable=False),
        sa.Column("frequency_90d", sa.Integer(), nullable=False),
        sa.Column("monetary_90d_gbp", sa.Double(), nullable=False),
        sa.Column("mean_purchase_gap_180d", sa.Double()),
        sa.Column("recency_gap_ratio", sa.Double()),
        sa.Column("frequency_change_90d", sa.Integer(), nullable=False),
        sa.Column("spend_change_90d_gbp", sa.Double(), nullable=False),
        sa.Column("risk_score", sa.Double(), nullable=False),
        sa.Column("shap_base_value", sa.Double(), nullable=False),
        sa.Column("shap_contributions", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("risk_score BETWEEN 0 AND 1", name="ck_churn_risk_score"),
        sa.CheckConstraint("shap_base_value BETWEEN 0 AND 1", name="ck_churn_shap_base"),
        sa.CheckConstraint(
            "recency_days >= 0 AND frequency_90d >= 0 AND monetary_90d_gbp >= 0",
            name="ck_churn_rfm_nonnegative",
        ),
        sa.CheckConstraint(
            "(mean_purchase_gap_180d IS NULL AND recency_gap_ratio IS NULL) OR "
            "(mean_purchase_gap_180d IS NOT NULL AND recency_gap_ratio IS NOT NULL "
            "AND mean_purchase_gap_180d > 0 AND recency_gap_ratio >= 0)",
            name="ck_churn_cadence",
        ),
    )
    op.create_index(
        "ix_churn_predictions_run_rank", "churn_predictions",
        ["scoring_run_id", sa.text("risk_score DESC"), "customer_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_churn_predictions_run_rank", table_name="churn_predictions")
    op.drop_table("churn_predictions")
    op.drop_table("scoring_runs")
    op.drop_constraint("ck_customers_identity", "customers", type_="check")
    op.drop_constraint("ck_customers_source_pair", "customers", type_="check")
    op.drop_constraint("uq_customers_source_id", "customers", type_="unique")
    op.alter_column("customers", "email", existing_type=sa.String(255), nullable=False)
    op.drop_column("customers", "source_customer_id")
    op.drop_column("customers", "source")
