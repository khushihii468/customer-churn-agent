# Purchase behavior churn experiment

This experiment reuses the real Online Retail II purchase invoices and the existing 90-day lapse label. It preserves the Phase 2 files and scores so the comparison can be audited. Run it from the repository root after generating the [Phase 1 invoice data](online-retail-rfm.md) and the [Phase 2 predictions](retail-rfm-churn.md).

```bash
python -m pip install -r ml/requirements-behavior.txt
python -m ml.training.retail_behavior_churn
python -m unittest discover -s tests -p 'test_retail_behavior.py' -v
```

The command writes `behavior_features.csv`, `evaluation.json`, `churn_model.joblib`, and `batch_predictions.csv` under `ml/artifacts/retail_churn_behavior/`. The report includes every candidate's inner-fold average precision (AP), the exact fit and evaluation dates and counts, thresholds, confusion matrices, reliability bins, and the number of positive customers in each review list.

## What the RFM model missed

Across 26,285 eligible snapshots, median recency was 34 days, median 90-day frequency was two invoices, and median spend was £461.25. Spend was long-tailed. The 95th percentile was £2,987.93. About 14.3% of snapshots had no purchase in the most recent 90 days despite meeting the two-invoice eligibility rule over 180 days. Two customers with the same recent totals can have very different buying cadences or trends.

The earlier model made 1,404 false-positive and 385 false-negative predictions in July–September. The 46–90 day recency band contributed 627 false positives. The 1–21 day band still contained 219 false negatives. February 2011 had a median recency of 56 days and a 46.5% lapse rate, while July had a median of 28 days and a 30.5% rate. The September lapse rate was 25.1%. These changes show why both a fixed recency rule and a fixed probability cutoff can behave differently over time. The data does not identify the cause of the shift.

## Features and temporal boundaries

Let `t` be midnight at the snapshot date. Recent activity uses `[t−90d, t)`, and previous activity uses `[t−180d, t−90d)`. Cadence uses `[t−180d, t)`. The label uses `[t, t+90d)`. The same eligibility rules, RFM values, and labels are used for every candidate.

| Feature | Calculation and reason |
|---|---|
| Mean purchase gap | Average days between consecutive distinct purchase dates within the 180-day history. This estimates the customer's typical cadence and avoids treating multiple invoices on one day as a zero-day gap. The median observed value was 38.7 days. |
| Recency divided by mean gap | Days since last purchase divided by the customer's mean gap. A value of two means twice their observed average gap has elapsed. A gap requires two distinct dates. Both cadence features are missing in 4.8% of rows and use medians fitted within each training fold. |
| Frequency change | Current 90-day invoice count minus the preceding 90-day count. A negative value can indicate slowing purchases. The change is negative in 36.1% of rows, zero in 26.7%, and positive in 37.2%. The previous count appears in the audit CSV. With current count and change already in the model, adding the previous count would exactly duplicate that information. |
| Spend change | Current 90-day GBP purchase spend minus spend in the preceding 90 days. It captures declines in basket spend or shopping volume. Absolute changes handle previous periods with zero spend. The median change was −£8.38. |

Average order value is derived from the recent frequency and spend already available, and is undefined in the 14.3% of rows with no recent purchases. Tenure measured from the first workbook purchase is censored by the dataset start, and the dataset has no registration date. Interval variability needs at least two gaps, and 45.0% of snapshots have fewer than three distinct purchase days. Those three features were excluded from model fitting.

## Evaluation protocol

- **Development backtests.** Score February 1, March 1, and April 1, 2011 as separate outer origins. At each origin use only completed label windows. Inside those rows, take the latest two or three usable inner validation dates. Each inner fit again uses only labels that have matured by its validation date. The outer labels are used to evaluate the selection procedure.
- **Historical comparison.** Freeze one model on July 1 and score the July, August, and September snapshots without refitting. July selection uses February, March, and April as its inner validation origins. The July fit uses 18,961 rows through April 1 with completed outcomes. This later comparison has already been inspected in Phase 2. All results come from one historical retailer. Repeat customers and overlapping outcomes across backtest origins make the month results correlated. A clean confirmation requires newer data.
- **Small candidate grid.** Compare RFM alone, RFM plus cadence, RFM plus trend, and RFM plus both. Logistic Regression tries `C` of 0.1 and 1. Random Forest tries depths 4 and 8 with 100 trees and 20 samples per leaf. XGBoost tries depths 2 and 3 with 100 rounds and learning rate 0.05. Fit medians and any scaling inside each training pipeline. Select by mean inner-date AP. Require at least 0.005 AP improvement over the same family's best RFM candidate to retain an augmented feature set. Fit the classification cutoff to inner out-of-sample F1. No historical July–September labels enter selection.
- **Review capacity and calibration.** Rank customers separately each month and measure precision among the first 200. Use customer ID only to break score ties. Report Brier score, log loss, mean predicted and observed risk, and five reliability bins. Recency ranking and classification use days. Its probability metrics use a one-feature logistic risk mapping fitted on the available training rows. The learned model probabilities are evaluated as exported, without calibration fitting on the evaluation periods.

## Observed results

The validation-selected model beat its same-family, same-setting RFM comparison on AP at all three development origins. AP was 0.656 vs 0.617 in February, 0.623 vs 0.595 in March, and 0.616 vs 0.594 in April. Review precision was 70.5% vs 70.5%, 66.5% vs 63.5%, and 69.0% vs 62.5%. In March, the simple recency rule achieved 67.5% review precision, slightly ahead of the selected model.

At the July origin, the selected model was the depth-8 Random Forest with both added groups. Holding family and depth fixed, its mean inner AP was **0.600** for RFM, **0.622** with cadence, **0.630** with trend, and **0.636** with both. Trend supplied the larger standalone lift. The combined model adds a smaller gain over trend alone, so evidence for keeping both groups is more tentative than evidence for keeping the trends.

| July–September historical comparison | AP | ROC-AUC | Precision | Recall | F1 | Precision at 200 | Brier | Log loss |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Recency rule | 0.404 | 0.618 | 0.328 | 0.732 | 0.453 | 47.2% | 0.201 | 0.591 |
| Frozen Phase 2 Logistic RFM | 0.425 | 0.671 | 0.376 | 0.688 | 0.486 | 48.3% | 0.191 | 0.563 |
| Matched Random Forest RFM | 0.461 | 0.711 | 0.346 | 0.901 | 0.500 | 53.5% | 0.189 | 0.555 |
| Logistic Regression with trend | 0.452 | 0.706 | 0.363 | 0.895 | 0.517 | 49.5% | 0.191 | 0.560 |
| **Random Forest with cadence and trend** | **0.498** | **0.743** | 0.358 | 0.938 | 0.519 | **55.3%** | **0.182** | **0.536** |
| XGBoost with cadence and trend | 0.495 | 0.742 | 0.359 | 0.941 | 0.520 | 54.7% | 0.183 | 0.539 |

The selected forest found 332 positive customer snapshots among 600 review slots, versus 321 for the matched forest and 290 for the frozen Phase 2 model. Its F1 cutoff of 0.25285 flagged 3,227 rows, including 2,071 false positives. Review capacity is a better operating rule for this experiment than acting on every flagged row. Its Brier score and log loss improved, but its mean probability was 37.4% against 28.0% observed. Even the 20–40% probability bin averaged 30.9% predicted and 18.6% observed. Use the result as evidence for a better ranking, with probability reliability still limited.

## Explainability

The selected Random Forest uses class-1 TreeSHAP. Each signed contribution is in probability units. Add the training reference value and all seven contributions to reproduce the probability. All 4,404 historical predictions reconstructed within `1e-6`. The same explanation module supports Logistic Regression and XGBoost in log-odds space, where the sum passes through the sigmoid. Related features can share attribution, so these values explain the fitted score and do not establish that any feature caused churn.
