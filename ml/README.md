# RetailIQ offline ML

The deployed API reads the frozen historical scores from PostgreSQL. This directory preserves the offline code used to produce and evaluate those scores.

- [UCI ingestion and point-in-time RFM features](../docs/ml/online-retail-rfm.md)
- [Chronological RFM baseline and model comparison](../docs/ml/retail-rfm-churn.md)
- [Behavioral-feature experiments and selected Random Forest](../docs/ml/retail-behavior-churn.md)

For local ML tests, install `ml/requirements-data.txt` and `ml/requirements-behavior.txt` in a Python 3.12 environment, then run `make ml-test`. The original legacy implementation remains available on `codex/retailiq-legacy`.
