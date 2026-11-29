"""Build point-in-time recency, frequency, and monetary (RFM) features."""

from __future__ import annotations

import pandas as pd


ELIGIBILITY_DAYS = 180
MIN_PURCHASES = 2
RFM_DAYS = 90
PREDICTION_DAYS = 90


def build_rfm_snapshot(invoices: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Build one row per eligible customer using only invoices before as_of."""
    history_start = as_of - pd.Timedelta(days=ELIGIBILITY_DAYS)
    history = invoices.loc[invoices["invoice_date"].ge(history_start) & invoices["invoice_date"].lt(as_of)]
    by_customer = history.groupby("customer_id")["invoice_date"]
    counts = by_customer.size()
    eligible_ids = counts[counts.ge(MIN_PURCHASES)].index

    recent_start = as_of - pd.Timedelta(days=RFM_DAYS)
    recent = history.loc[history["invoice_date"].ge(recent_start)].groupby("customer_id")

    snapshot = pd.DataFrame(index=eligible_ids)
    snapshot["as_of"] = as_of
    snapshot["recency_days"] = (as_of - by_customer.max().reindex(eligible_ids)).dt.days
    snapshot["frequency_90d"] = recent.size().reindex(eligible_ids, fill_value=0)
    snapshot["monetary_90d_gbp"] = recent["purchase_spend_gbp"].sum().reindex(eligible_ids, fill_value=0.0)
    return snapshot.reset_index()


def build_rfm_dataset(
    invoices: pd.DataFrame, coverage_start: pd.Timestamp, coverage_end: pd.Timestamp,
    *, snapshot_builder=build_rfm_snapshot,
) -> pd.DataFrame:
    """Label monthly snapshots inside [coverage_start, coverage_end)."""
    prediction_window = pd.Timedelta(days=PREDICTION_DAYS)
    dates = pd.date_range(
        start=coverage_start + pd.Timedelta(days=ELIGIBILITY_DAYS),
        end=coverage_end - prediction_window,
        freq="MS",
    )
    if dates.empty:
        raise ValueError("No month-start snapshot has complete history and 90 days of follow-up.")

    snapshots = []
    for as_of in dates:
        snapshot = snapshot_builder(invoices, as_of)
        future = invoices.loc[
            invoices["invoice_date"].ge(as_of) & invoices["invoice_date"].lt(as_of + prediction_window)
        ]
        snapshot["churn_label"] = (~snapshot["customer_id"].isin(future["customer_id"])).astype(int)
        snapshots.append(snapshot)

    dataset = pd.concat(snapshots, ignore_index=True)
    if dataset.empty:
        raise ValueError("No eligible repeat customers were found in any snapshot.")
    return dataset
