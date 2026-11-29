"""Add purchase cadence and changes between adjacent periods to the RFM snapshot."""

from __future__ import annotations

import pandas as pd

from ml.features.retail_rfm import ELIGIBILITY_DAYS, RFM_DAYS, build_rfm_snapshot


CADENCE = ["mean_purchase_gap_180d", "recency_gap_ratio"]
TREND = ["frequency_change_90d", "spend_change_90d_gbp"]


def build_behavior_snapshot(invoices: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    snapshot = build_rfm_snapshot(invoices, as_of).set_index("customer_id")
    lookback_start = as_of - pd.Timedelta(days=ELIGIBILITY_DAYS)
    recent_start = as_of - pd.Timedelta(days=RFM_DAYS)
    history = invoices.loc[invoices["invoice_date"].ge(lookback_start) & invoices["invoice_date"].lt(as_of)]
    prior = history.loc[history["invoice_date"].lt(recent_start)].groupby("customer_id")

    snapshot["previous_frequency_90d"] = prior.size().reindex(snapshot.index, fill_value=0)
    previous_spend = prior["purchase_spend_gbp"].sum().reindex(snapshot.index, fill_value=0.0)
    snapshot["frequency_change_90d"] = snapshot["frequency_90d"] - snapshot["previous_frequency_90d"]
    snapshot["spend_change_90d_gbp"] = snapshot["monetary_90d_gbp"] - previous_spend

    days = history[["customer_id", "invoice_date"]].drop_duplicates().sort_values(["customer_id", "invoice_date"])
    days["gap_days"] = days.groupby("customer_id")["invoice_date"].diff().dt.days
    gaps = days.groupby("customer_id")["gap_days"]
    snapshot["mean_purchase_gap_180d"] = gaps.mean().reindex(snapshot.index)
    snapshot["recency_gap_ratio"] = snapshot["recency_days"] / snapshot["mean_purchase_gap_180d"]
    # The count is for the data audit. It is not a model input.
    snapshot["purchase_days_180d"] = days.groupby("customer_id").size().reindex(snapshot.index)
    return snapshot.reset_index()
