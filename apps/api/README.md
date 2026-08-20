# RetailIQ API

FastAPI backend for RetailIQ. Milestone 2 adds the initial PostgreSQL schema, SQLAlchemy ORM models, Alembic migration, and reference seed data.

Milestone 9 adds read-only analytics endpoints for dashboard summary, customer churn risk, and pricing recommendations backed by generated ML outputs.

Milestone 13 adds a Docker image for the API and a Compose-based local runtime with PostgreSQL and the frontend.

Milestone 14 adds a production deployment path using `docker-compose.prod.yml` and deployment scripts under `infra/scripts`.

## Commands

```bash
uv sync --dev
uv run uvicorn retailiq_api.main:app --app-dir src --reload
uv run alembic -c ../../alembic.ini upgrade head
uv run pytest
uv run ruff check src tests
```
