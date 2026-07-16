# RetailIQ

RetailIQ is a monorepo for an AI-powered customer retention and dynamic pricing platform. Milestone 1 sets up the backend foundation, repository layout, configuration model, and PostgreSQL connectivity layer. Milestone 2 adds the first production-oriented PostgreSQL schema, Alembic migration, and reference seed data.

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


