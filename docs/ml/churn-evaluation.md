# Churn Model Evaluation

Milestone 6 adds a real evaluation step for the churn model.

## What this milestone builds

The evaluation job loads the serialized churn artifact, scores a feature dataset, and writes:

- `ml/evaluation/churn_model/evaluation_summary.json`

## Why this exists

Training accuracy alone is not enough for a churn model.

This evaluation layer records:

- accuracy
- precision
- recall
- F1 score
- ROC AUC
- confusion matrix
- false positive examples
- false negative examples
- model/runtime version compatibility

## Run

From the repository root:

```bash
python3 -m ml.evaluation.churn_model_eval \
  --model-path ml/artifacts/churn_model/churn_model.joblib \
  --input-path data/processed/features/sample_check/customer_churn_features.csv \
  --output-dir ml/evaluation/churn_model
```

## Verification

Run:

```bash
python3 -m unittest tests/test_churn_evaluation.py
```

Then inspect:

- `ml/evaluation/churn_model/evaluation_summary.json`
