"""Turn the UCI Online Retail II workbook into purchase invoices and churn snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from ml.features.retail_rfm import (
    ELIGIBILITY_DAYS,
    MIN_PURCHASES,
    PREDICTION_DAYS,
    RFM_DAYS,
    build_rfm_dataset,
)


DEFAULT_WORKBOOK = Path("data/raw/online_retail_II.xlsx")
DEFAULT_OUTPUT = Path("data/processed/online_retail_ii")
SOURCE_URL = "https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii"
WORKBOOK_COLUMNS = {
    "Invoice": "invoice_id",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_timestamp",
    "Price": "unit_price_gbp",
    "Customer ID": "customer_id",
    "Country": "country",
}


def read_workbook(path: Path) -> tuple[pd.DataFrame, list[dict]]:
    if not path.is_file():
        raise FileNotFoundError(f"Place the UCI Online Retail II workbook at {path}")

    frames = []
    sheets = []
    with pd.ExcelFile(path, engine="openpyxl") as workbook:
        for name in workbook.sheet_names:
            frame = workbook.parse(name, keep_default_na=False, na_values=[""])
            frame.columns = frame.columns.str.strip()
            missing_columns = set(WORKBOOK_COLUMNS) - set(frame.columns)
            if missing_columns:
                raise ValueError(f"Sheet {name!r} is missing columns: {sorted(missing_columns)}")

            frame = frame[list(WORKBOOK_COLUMNS)].rename(columns=WORKBOOK_COLUMNS)
            dates = pd.to_datetime(frame["invoice_timestamp"], errors="coerce")
            sheets.append({
                "name": name,
                "rows": len(frame),
                "first_timestamp": dates.min().isoformat(),
                "last_timestamp": dates.max().isoformat(),
                "exact_duplicates_within_sheet": int(frame.duplicated().sum()),
            })
            frames.append(frame)

    return pd.concat(frames, ignore_index=True), sheets


def build_purchase_invoices(lines: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Count source issues, filter qualifying lines, and sum one row per invoice."""
    timestamps = pd.to_datetime(lines["invoice_timestamp"], errors="coerce")
    if not timestamps.notna().any():
        raise ValueError("The workbook has no valid invoice timestamps.")

    invoice_ids = lines["invoice_id"].astype("string").str.strip().str.replace(r"\.0+$", "", regex=True)
    cancellations = invoice_ids.str.upper().str.startswith("C", na=False)
    duplicate_lines = lines.duplicated()
    audit = {
        "line_count": len(lines),
        "missing_by_column": lines.isna().sum().astype(int).to_dict(),
        "first_timestamp": timestamps.min().isoformat(),
        "last_timestamp": timestamps.max().isoformat(),
        "exact_duplicate_lines": int(duplicate_lines.sum()),
        "cancellation_lines": int(cancellations.sum()),
        "cancellation_invoice_ids": int(invoice_ids[cancellations].nunique()),
    }

    customer_ids = lines["customer_id"].astype("string").str.strip().str.replace(r"\.0+$", "", regex=True)
    quantities = pd.to_numeric(lines["quantity"], errors="coerce")
    prices = pd.to_numeric(lines["unit_price_gbp"], errors="coerce")

    keep = ~duplicate_lines
    removed = {"exact_duplicates": int(duplicate_lines.sum())}
    # Count each removed line once, even when several exclusion rules match it.
    valid_quantity = (quantities.gt(0) & quantities.lt(float("inf"))).fillna(False)
    valid_price = (prices.gt(0) & prices.lt(float("inf"))).fillna(False)
    filters = {
        "cancellations": cancellations,
        "missing_or_invalid_customer": ~customer_ids.str.fullmatch(r"[0-9]+", na=False),
        "missing_invoice_or_invalid_date": invoice_ids.isna() | invoice_ids.eq("").fillna(False) | timestamps.isna(),
        "nonpositive_or_invalid_quantity_or_price": ~(valid_quantity & valid_price),
    }
    for name, invalid in filters.items():
        removed[name] = int((keep & invalid).sum())
        keep &= ~invalid

    purchases = pd.DataFrame({
        "customer_id": customer_ids[keep],
        "invoice_id": invoice_ids[keep],
        "invoice_date": timestamps[keep].dt.normalize(),
        "purchase_spend_gbp": quantities[keep] * prices[keep],
    })

    # Keep an invoice on its first observed day so later conflicts cannot change past spend.
    keys = ["customer_id", "invoice_id"]
    first_invoice_date = purchases.groupby(keys)["invoice_date"].transform("min")
    later_date = purchases["invoice_date"].ne(first_invoice_date)
    removed["invoice_lines_on_conflicting_later_dates"] = int(later_date.sum())
    purchases = purchases.loc[~later_date]
    if purchases.empty:
        raise ValueError("No qualifying purchase lines remain after preprocessing.")

    invoices = (
        purchases.groupby(keys, as_index=False)
        .agg(invoice_date=("invoice_date", "first"), purchase_spend_gbp=("purchase_spend_gbp", "sum"))
        .sort_values(["invoice_date", *keys], ignore_index=True)
    )
    audit["removed_lines_by_first_reason"] = removed
    audit["qualifying_purchase_lines"] = len(purchases)
    return invoices, audit


def purchase_statistics(invoices: pd.DataFrame) -> dict:
    invoice_counts = invoices.groupby("customer_id").size()
    purchase_days = (
        invoices[["customer_id", "invoice_date"]].drop_duplicates()
        .sort_values(["customer_id", "invoice_date"])
    )
    gaps = purchase_days.groupby("customer_id")["invoice_date"].diff().dt.days.dropna()
    return {
        "invoices": len(invoices),
        "customers": len(invoice_counts),
        "customers_with_multiple_invoices": int(invoice_counts.gt(1).sum()),
        "median_invoices_per_customer": float(invoice_counts.median()),
        "median_invoice_spend_gbp": round(float(invoices["purchase_spend_gbp"].median()), 2),
        "purchase_day_gap_count": len(gaps),
        "median_days_between_purchase_days": float(gaps.median()) if len(gaps) else None,
        "p75_days_between_purchase_days": float(gaps.quantile(0.75)) if len(gaps) else None,
        "gap_share_at_most_90_days": round(float(gaps.le(PREDICTION_DAYS).mean()), 4) if len(gaps) else None,
    }


def run_pipeline(workbook_path: Path, output_dir: Path) -> dict:
    lines, sheets = read_workbook(workbook_path)
    invoices, raw = build_purchase_invoices(lines)
    raw["additional_exact_duplicates_across_sheets"] = raw["exact_duplicate_lines"] - sum(
        sheet["exact_duplicates_within_sheet"] for sheet in sheets
    )
    # Exclude the first and last calendar days from assumed full coverage.
    coverage_start = pd.Timestamp(raw["first_timestamp"]).normalize() + pd.Timedelta(days=1)
    coverage_end = pd.Timestamp(raw["last_timestamp"]).normalize()
    features = build_rfm_dataset(invoices, coverage_start, coverage_end)
    by_snapshot = features.groupby("as_of")["churn_label"].agg(rows="size", churned="sum")

    with workbook_path.open("rb") as workbook:
        checksum = hashlib.file_digest(workbook, "sha256").hexdigest()
    summary = {
        "source": {"url": SOURCE_URL, "filename": workbook_path.name, "sha256": checksum, "sheets": sheets},
        "workbook_columns": WORKBOOK_COLUMNS,
        "raw": raw,
        "purchases": purchase_statistics(invoices),
        "features": {
            "coverage_start_inclusive": coverage_start.date().isoformat(),
            "coverage_end_exclusive": coverage_end.date().isoformat(),
            "eligibility_days": ELIGIBILITY_DAYS,
            "minimum_invoices_for_eligibility": MIN_PURCHASES,
            "frequency_and_spend_days": RFM_DAYS,
            "prediction_days": PREDICTION_DAYS,
            "rows": len(features),
            "customers": int(features["customer_id"].nunique()),
            "first_snapshot": features["as_of"].min().date().isoformat(),
            "last_snapshot": features["as_of"].max().date().isoformat(),
            "churned_rows": int(features["churn_label"].sum()),
            "churn_rate": round(float(features["churn_label"].mean()), 4),
            "snapshots": [
                {"as_of": as_of.date().isoformat(), "rows": int(row.rows), "churned": int(row.churned)}
                for as_of, row in by_snapshot.iterrows()
            ],
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    invoices.to_csv(output_dir / "purchase_invoices.csv", index=False, float_format="%.6f")
    features.to_csv(output_dir / "customer_rfm.csv", index=False, float_format="%.6f")
    (output_dir / "dataset_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        summary = run_pipeline(args.input, args.output_dir)
    except (FileNotFoundError, ValueError) as error:
        parser.exit(status=1, message=f"{error}\n")
    print(f"Wrote {summary['purchases']['invoices']:,} invoices and {summary['features']['rows']:,} RFM rows to {args.output_dir}")


if __name__ == "__main__":
    main()
