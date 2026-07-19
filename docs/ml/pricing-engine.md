# Pricing Recommendation Engine

Milestone 8 adds the first pricing recommendation engine.

## What this milestone builds

The pricing job loads:

- the churn classification artifact
- the demand regression artifact
- engineered customer and product feature tables
- product catalog, competitor prices, and inventory snapshots

It writes:

- `ml/inference/pricing_output/pricing_recommendations.csv`
- `ml/inference/pricing_output/pricing_summary.json`

## Why this approach

Pricing decisions should not come directly from a single model score.

This engine combines:

- churn probability
- forecast demand
- competitor price gap
- inventory cover

Then it applies explicit pricing policy rules to produce:

- recommended discount percent
- recommended price
- top human-readable reasons

## Run

From the repository root:

```bash
python3 -m ml.inference.pricing_engine \
  --churn-model-path ml/artifacts/churn_model/churn_model.joblib \
  --demand-model-path ml/artifacts/demand_model/demand_model.joblib \
  --customer-features-path data/processed/features/sample_check/customer_churn_features.csv \
  --product-features-path data/processed/features/sample_check/product_demand_features.csv \
  --products-path data/processed/synthetic/sample_check/products.csv \
  --competitor-prices-path data/processed/synthetic/sample_check/competitor_prices.csv \
  --inventory-snapshots-path data/processed/synthetic/sample_check/inventory_snapshots.csv \
  --output-dir ml/inference/pricing_output
```

## Verification

Run:

```bash
python3 -m unittest tests/test_pricing_engine.py
```

Then inspect:

- `ml/inference/pricing_output/pricing_recommendations.csv`
- `ml/inference/pricing_output/pricing_summary.json`
