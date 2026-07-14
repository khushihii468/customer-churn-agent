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

## Milestone 2 Run Instructions

### 1. Create PostgreSQL database

Manual action required.

Example using `psql`:

```sql
CREATE DATABASE retailiq;
CREATE USER retailiq_user WITH PASSWORD 'change_me';
GRANT ALL PRIVILEGES ON DATABASE retailiq TO retailiq_user;
```

### 2. Create environment file

Manual action required.

```bash
cp .env.example .env
```

Update the PostgreSQL values in `.env` to match your local setup.

### 3. Create backend virtual environment and install dependencies

```bash
cd /Users/khushinayak/customer\ churn\ agent/apps/api
uv sync --dev
```

### 4. Run the database migration

```bash
uv run alembic -c ../../alembic.ini upgrade head
```

### 5. Seed reference data

Manual action required.

```bash
psql "postgresql://retailiq_user:change_me@localhost:5432/retailiq" -f "/Users/khushinayak/customer churn agent/sql/seeds/001_reference_data.sql"
```

Replace the connection values with your actual `.env` credentials if they differ.

### 6. Run the API

```bash
uv run uvicorn retailiq_api.main:app --app-dir src --reload --host 0.0.0.0 --port 8000
```

### 7. Verify the API

Open these endpoints:

- [http://localhost:8000/health](http://localhost:8000/health)
- [http://localhost:8000/api/v1/health/db](http://localhost:8000/api/v1/health/db)
- [http://localhost:8000/docs](http://localhost:8000/docs)

Expected results:

- `/health` returns service metadata and `status: "ok"`.
- `/api/v1/health/db` returns `database: "up"` if PostgreSQL credentials are correct.
- `/docs` shows the FastAPI OpenAPI UI.
- `uv run alembic -c ../../alembic.ini current` should show revision `20260714_01`.
- `SELECT * FROM categories;` should return 5 rows.
- `SELECT * FROM event_types;` should return 8 rows.

## Milestone 2 Manual Verification

- Confirm the directory structure exists as documented.
- Confirm `uv sync --dev` completes successfully.
- Confirm the migration created all core tables.
- Confirm the seed SQL populated `categories` and `event_types`.
- Confirm the API starts without editing Python code.
- Confirm `/health` works.
- Confirm `/api/v1/health/db` succeeds against your PostgreSQL instance.

## What Could Go Wrong

- PostgreSQL is not running.
- `.env` values do not match the actual database credentials.
- Port `8000` is already in use.
- `uv sync --dev` fails if network access is unavailable on your machine.
- The Alembic command is run from the wrong directory.
- The database user lacks permission to create tables.

## Troubleshooting

- Test PostgreSQL separately with `psql -h localhost -U retailiq_user -d retailiq`.
- If the DB health endpoint fails, recheck `POSTGRES_*` values in `.env`.
- If `8000` is occupied, run Uvicorn with `--port 8001`.
- If imports fail, ensure you launched the app from `apps/api` with `--app-dir src`.
- If the migration fails, run `uv run alembic -c ../../alembic.ini current` to inspect revision state.
- If seed inserts fail, check that `categories` and `event_types` exist first.

## Next Milestone Preview

Milestone 3 will add a synthetic data generator so the schema can be populated with realistic customer, session, transaction, inventory, and competitor-price histories.
