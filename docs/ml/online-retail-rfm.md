# Online Retail II ingestion and RFM features

This pipeline prepares historical customer data for RetailIQ's churn project. It reads the original workbook, cleans and aggregates transaction lines into invoices, and writes dated RFM features and labels. It uses Python 3.12 and runs independently of the app and model training.

## Get the source data

Daqing Chen (2012), *Online Retail II*, UCI Machine Learning Repository, DOI `10.24432/C5CG6D`. UCI distributes the dataset under CC BY 4.0. The records come from a UK-based online retailer between December 2009 and December 2011 and include many wholesale customers. Unit prices are in GBP. [UCI dataset and license](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii)

Run these commands from the repository root.

```bash
mkdir -p data/raw
curl --fail --location --retry 2 \
  'https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip' \
  --output data/raw/online_retail_ii.zip
unzip -t data/raw/online_retail_ii.zip
unzip -n data/raw/online_retail_ii.zip online_retail_II.xlsx -d data/raw
shasum -a 256 data/raw/online_retail_II.xlsx
```

For a manual download, use the [official UCI ZIP](https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip) and extract `online_retail_II.xlsx` to `data/raw/online_retail_II.xlsx`. An existing `.gitignore` rule covers the workbook, the ZIP, and the generated datasets. The pipeline validates the workbook columns and records the extracted workbook's SHA-256 so that runs can be compared.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r ml/requirements-data.txt
python -m ml.pipelines.online_retail
python -m unittest discover -s tests -p 'test_online_retail_pipeline.py' -v
```

The default output directory is `data/processed/online_retail_ii/`. Use `--input` and `--output-dir` to choose other paths.

| Output | Contents |
|---|---|
| `purchase_invoices.csv` | One row per qualifying customer invoice, with its calendar date and total purchase spend in GBP. |
| `customer_rfm.csv` | One row per eligible customer and month-start snapshot, with the three RFM features and the historical churn label. |
| `dataset_summary.json` | Workbook checksum and sheet coverage, source column mapping, missing values, duplicates, cancellations, removal counts, purchasing cadence, and feature cohort counts by snapshot. |

## Explain the decisions

**A source row is a transaction line.** The eight columns are `Invoice`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `Price`, `Customer ID`, and `Country`. Read both sheets and remove exact eight-column repeats across them. Keep distinct lines on the same invoice. An exact repeat can represent a genuine repeated item scan, so removing it is an explicit assumption. Exclude cancellation references starting with `C` (case-insensitive), missing or invalid customer IDs, missing invoice references or unusable dates, and nonpositive or unusable quantities or prices. If a customer–invoice ID appears on multiple calendar days, keep its first qualifying day and count the excluded later lines. This prevents a later conflicting line from changing past invoice spend. Purchase spend sums `Quantity × Price` across the qualifying lines of each invoice. It represents positive purchases before refunds.

**A feature row represents what was known on a date.** Require two qualifying invoices during the preceding 180 days to focus on repeat customers. Use the last invoice before the snapshot for recency, count invoices over the preceding 90 days for frequency, and sum their GBP spend for monetary value. A repeat customer with no invoices in the last 90 days can still be eligible and have zero frequency and spend. Customer ID identifies the row and the snapshot date determines the windows.

**Churn is a period without a purchase.** The label is `1` if the customer places zero qualifying invoices in the following 90 days, and `0` otherwise. Use 90 days as a starting horizon for this non-subscription retailer. It gives occasional repeat buyers time to return and can be compared with the observed purchase-day gaps in the report. It represents a 90-day lapse, with no claim about permanent loss. Measured purchase gaps include customers who returned within the dataset's coverage, so they are descriptive rather than an estimate of every customer's buying interval.

**The snapshot date separates input from outcome.** All history intervals include their start and end just before `as_of`. The label interval includes `as_of` and ends just before `as_of + 90 days`. Generate month-start snapshots only when the source covers the full 180 days of history and 90 days of follow-up. Treat the raw workbook's first and last observed calendar days as partial when checking coverage. The same customer may appear at several dates, and label windows may overlap. The evaluation uses chronological splits and trains only on completed label windows. [Evaluation protocol](retail-behavior-churn.md#evaluation-protocol)

## Results from the official workbook

The two sheets contain 525,461 and 541,910 rows. Together they cover December 1, 2009 through December 9, 2011, with overlapping dates in December 2010. Of 34,335 exact duplicate lines, 22,202 were additional matches across sheets. Customer ID was missing on 243,007 lines and description was missing on 4,382. The other six columns had no blanks. There were 19,494 cancellation-prefixed lines before deduplication. These source counts can overlap. The report also breaks down mutually exclusive removals so its totals reconcile.

Cleaning retained 779,425 purchase lines, yielding 36,969 invoices for 5,878 customers. The median customer had three invoices and the median invoice spend was £303.04. Among observed gaps between distinct purchase days for the same customer, the median was 31 days, the 75th percentile was 70 days, and 80.7% were at most 90 days. A 90-day horizon is therefore beyond the typical observed gap and gives many repeat customers time to return.

The feature CSV contains 26,285 rows for 3,330 distinct customers across 16 month-start snapshots from June 2010 to September 2011. Of those rows, 9,549 (36.33%) have the positive label. The workbook used for these figures has SHA-256 `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`.
