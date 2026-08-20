# RetailIQ

RetailIQ is a monorepo for an AI-powered customer retention and dynamic pricing platform. Milestone 1 sets up the backend foundation, repository layout, configuration model, and PostgreSQL connectivity layer. Milestone 2 adds the first production-oriented PostgreSQL schema, Alembic migration, and reference seed data. Milestone 3 adds a deterministic synthetic data generator that populates schema-aligned CSV datasets for downstream ML and analytics work. Milestone 4 adds the first feature engineering pipeline for churn and demand modeling. Milestone 5 adds the first churn model training pipeline. Milestone 6 adds churn model evaluation and error analysis outputs. Milestone 7 adds the first demand prediction model training pipeline. Milestone 8 adds the first pricing recommendation engine. Milestone 9 exposes churn, demand, and pricing outputs through FastAPI endpoints. Milestone 11 adds SHAP-based explainability artifacts and API-backed explanation panels. Milestone 12 adds regression coverage and project-level verification targets. Milestone 13 adds Dockerization for the API, frontend, and PostgreSQL stack. Milestone 14 adds a production-oriented single-host deployment path.

## Repository Layout

- `apps/api`: FastAPI service, SQLAlchemy session layer, configuration, and API routes.
- `apps/web`: reserved React + TypeScript app location for later milestones.
- `ml`: feature engineering, training, inference, and evaluation code outside the API runtime.
- `data`: raw, interim, processed, and external datasets.
- `sql`: DDL, views, marts, and seed SQL.
- `alembic`: migration source of truth.
- `infra`: deployment, Docker, and operational scripts.
- `docs`: architecture, API, ML, and runbook documentation.
- `config`: non-secret configuration assets such as logging templates.
- `tests`: repo-level integration and end-to-end tests.


