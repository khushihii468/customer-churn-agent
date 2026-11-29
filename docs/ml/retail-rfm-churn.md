# Churn training on Online Retail II

This experiment starts with the RFM CSV from [Phase 1](online-retail-rfm.md). The target is a 90-day period without a qualifying purchase among eligible repeat customers. Each row represents a customer on a snapshot date. The model sees recency, invoice frequency, and GBP purchase spend. Customer ID, snapshot date, and the actual churn label are excluded from model inputs.

## Reproduce the experiment

From the repository root with Python 3.12 and `data/processed/online_retail_ii/customer_rfm.csv` available:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r ml/requirements-churn.txt
python -m ml.training.retail_churn
python -m unittest discover -s tests -p 'test_retail_churn.py' -v
```

The [training command](../../ml/training/retail_churn.py) accepts `--input`, `--output-dir`, `--validation-start`, and `--test-start`. The default run uses the dates below. Artifacts are written to `ml/artifacts/retail_rfm_churn/`.

| Artifact | Contents |
|---|---|
| `churn_model.joblib` | The selected scikit-learn pipeline with fitted preprocessing and classifier, feature order, validation-selected threshold, and training reference for SHAP. |
| `evaluation.json` | Input checksum, versions, all snapshot dates and class counts, model and threshold selection, metrics and confusion matrices for all three approaches, and SHAP verification. |
| `batch_predictions.csv` | The selected model's score and decision for every held-out customer snapshot, with the actual label, three RFM inputs, and SHAP base value and contributions. |

## Time split

| Split | Snapshot dates | Rows | Label 0 | Label 1 | Last label end, exclusive |
|---|---|---:|---:|---:|---|
| Train | First of each month, June–December 2010 | 11,499 | 7,523 | 3,976 | March 1, 2011 |
| Validation | March 1 and April 1, 2011 | 3,605 | 2,087 | 1,518 | June 30, 2011 |
| Test | July 1, August 1, and September 1, 2011 | 4,404 | 3,172 | 1,232 | November 30, 2011 |
| Excluded across boundaries | January 1, February 1, May 1, and June 1, 2011 | 6,777 | 3,954 | 2,823 | — |

Each label uses `[as_of, as_of + 90 days)`. A training label must end by the first validation snapshot, and a validation label must end by the first test snapshot. January, February, May, and June snapshots would cross one of those boundaries, so the split excludes them. Within a split, windows can overlap and repeat customers can appear on more than one date. This simulates scoring known customers over time, and the resulting rows are correlated.

## How to explain the comparison

1. **Train.** The recency baseline ranks customers by days since their last purchase. Logistic Regression fits `StandardScaler` and its coefficients on training data only. Random Forest uses the same three features at their original scale and one fixed configuration of 100 trees, maximum depth 8, and at least 20 samples per leaf. Neither fitted model uses the validation period to estimate its parameters.
2. **Select on validation.** Average precision (AP) measures how well the ranking retrieves positive cases across thresholds. Logistic Regression had the highest validation AP at **0.605**, versus **0.588** for Random Forest and **0.587** for recency. For each approach, choose the cutoff that maximizes validation F1, which balances precision and recall. Use the higher cutoff in an exact tie. The selected probability cutoff is about **0.345**. The recency baseline cutoff is **22 days**.
3. **Report the later test period.** Apply the frozen thresholds to test. Random Forest leads Logistic Regression in test AP and F1. The chosen model stays Logistic Regression because the selection rule was set before test evaluation. The validation and test rankings come from different periods and do not establish that either model would consistently win on future data.

| Test approach | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | Confusion matrix `[[TN, FP], [FN, TP]]` |
|---|---:|---:|---:|---:|---:|---:|---|
| Recency rule | 0.506 | 0.328 | 0.732 | 0.453 | 0.618 | 0.404 | `[[1326, 1846], [330, 902]]` |
| Logistic Regression | 0.594 | 0.376 | 0.688 | 0.486 | 0.671 | 0.425 | `[[1768, 1404], [385, 847]]` |
| Random Forest | 0.555 | 0.369 | 0.834 | 0.512 | 0.709 | 0.460 | `[[1418, 1754], [205, 1027]]` |

### Error analysis and limitations

The test positive rate fell from **42.1%** on validation to **28.0%**. Within test, positive rates fell from **30.5%** in July to **28.4%** in August and **25.1%** in September. Logistic Regression's monthly ROC-AUC stayed near **0.67**, while AP fell from **0.457** to **0.434** to **0.394**. The lower prevalence affects precision and AP, while the drop in pooled ROC-AUC from validation to test also points to weaker ranking in the later period. The data alone does not establish the cause of the shift.

Logistic Regression flagged 2,251 test snapshots, of which **1,404** were false positives. The average predicted risk was **34.5%** versus **28.0%** observed. The scores were not calibrated. Classifying every test row as non-churn would achieve **72.0% accuracy** with zero churn recall, so accuracy by itself is misleading. The selected model is more useful for prioritizing a review list than for automatically contacting customers. This backtest covers one historical retailer and the target describes a purchase lapse, so these results do not demonstrate current retail performance or permanent customer loss.

## Explain a prediction

The [SHAP code](../../ml/explainability/retail_churn_shap.py) uses the selected model's fitted feature transformation. For Logistic Regression, a fixed sample of up to 100 training rows sets the reference. The base value and three signed contributions are in log-odds. Add them and apply the sigmoid to recover the predicted probability. For Random Forest, the explainer uses the fitted trees' training path counts and adds contributions directly in probability space for class `1`. The test suite exercises both paths. Training exports a batch only after every reconstructed probability is within `1e-6` of the pipeline's prediction. These contributions describe how the model scored a customer relative to its reference.
