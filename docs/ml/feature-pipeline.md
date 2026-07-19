# Feature Engineering Pipeline

Milestone 4 adds the first model-ready feature engineering pipeline for RetailIQ.

## Why this pipeline exists

The synthetic generator produces relational history. The next ML milestones need supervised training tables.

This pipeline converts the raw history into:

- `customer_churn_features.csv`
- `product_demand_features.csv`
- `manifest.json`

## Output datasets

### Customer churn

One row per customer with an observation snapshot and a future churn label.

Example feature groups:

- tenure and inactivity
- order frequency and revenue
- discount dependence
- cart abandonment behavior
- coupon engagement
- return rate

Label:

- `churn_label = 1` when the customer has no orders in the next 14 days after the snapshot.

### Product demand

One row per product with recent sales, inventory, and competitor context.

Example feature groups:

- recent units sold
- recent revenue
- average sold price
- average discount percent
- inventory levels
- competitor price gap

Label:

- `future_units_next_7d` as the supervised demand target.

## Run

From the repository root:

```bash
python3 -m ml.features.feature_pipeline \
  --input-dir data/processed/synthetic/sample_check \
  --output-dir data/processed/features/sample_check
```

## Verification

Run:

```bash
python3 -m unittest tests/test_feature_pipeline.py
```

Then inspect:

- `data/processed/features/sample_check/customer_churn_features.csv`
- `data/processed/features/sample_check/product_demand_features.csv`
- `data/processed/features/sample_check/manifest.json`
