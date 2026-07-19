# Demand Model Training

Milestone 7 adds the first real demand model training pipeline.

## What this milestone builds

The training job reads `product_demand_features.csv`, selects numeric feature columns, trains a random forest regressor, and writes:

- `ml/artifacts/demand_model/demand_model.joblib`
- `ml/artifacts/demand_model/training_summary.json`

## Why this approach

Random forest is a practical baseline for product demand:

- handles nonlinear tabular patterns
- works well with mixed scale numeric features
- requires little preprocessing
- provides feature importance for later pricing decisions

## Run

From the repository root:

```bash
python3 -m ml.training.demand_model \
  --input-path data/processed/features/sample_check/product_demand_features.csv \
  --output-dir ml/artifacts/demand_model
```

## Output

`training_summary.json` includes:

- dataset size
- target range
- train/test split sizes
- MAE
- RMSE
- R²
- top feature importances

## Verification

Run:

```bash
python3 -m unittest tests/test_demand_training.py
```

Then inspect:

- `ml/artifacts/demand_model/demand_model.joblib`
- `ml/artifacts/demand_model/training_summary.json`
