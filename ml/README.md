# ML Workspace

This directory holds feature engineering, training, inference, evaluation, and synthetic-data utilities outside the FastAPI runtime.

Milestone 3 adds the synthetic data pipeline at `ml/pipelines/synthetic_data.py`. It generates schema-aligned CSV datasets into `data/processed/synthetic`.

Milestone 4 adds the feature engineering pipeline at `ml/features/feature_pipeline.py`. It converts synthetic relational history into customer churn and product demand feature tables under `data/processed/features`.

Milestone 5 adds churn model training at `ml/training/churn_model.py`. It fits a logistic regression classifier from `customer_churn_features.csv` and stores serialized artifacts under `ml/artifacts/churn_model`.

Milestone 6 adds churn model evaluation at `ml/evaluation/churn_model_eval.py`. It scores a churn artifact against a feature dataset and writes metrics plus error-analysis outputs under `ml/evaluation/churn_model`.

Milestone 7 adds demand model training at `ml/training/demand_model.py`. It fits a random forest regressor from `product_demand_features.csv` and stores serialized artifacts under `ml/artifacts/demand_model`.

Milestone 8 adds the pricing recommendation engine at `ml/inference/pricing_engine.py`. It combines churn risk, demand forecast, inventory, and competitor context into batch pricing recommendations under `ml/inference/pricing_output`.

Milestone 11 adds SHAP explainability at `ml/explainability/shap_explanations.py`. It generates customer and product explanation artifacts consumed by the API and dashboard.
