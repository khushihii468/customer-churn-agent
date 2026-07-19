# Churn Model Training

Milestone 5 adds the first real churn model training pipeline.

## What this milestone builds

The training job reads `customer_churn_features.csv`, selects numeric feature columns, trains a logistic regression classifier, and writes:

- `ml/artifacts/churn_model/churn_model.joblib`
- `ml/artifacts/churn_model/training_summary.json`

## Why this approach

Logistic regression is a strong baseline for churn:

- fast to train
- stable on tabular features
- easy to inspect later for explainability
- appropriate before moving to more complex models

## Run

From the repository root:

```bash
python3 -m ml.training.churn_model \
  --input-path data/processed/features/sample_check/customer_churn_features.csv \
  --output-dir ml/artifacts/churn_model
```

## Output

`training_summary.json` includes:

- dataset size
- class balance
- train/test split sizes
- train accuracy
- test accuracy
- top coefficients by absolute magnitude

## Verification

Run:

```bash
python3 -m unittest tests/test_churn_training.py
```

Then inspect:

- `ml/artifacts/churn_model/churn_model.joblib`
- `ml/artifacts/churn_model/training_summary.json`
