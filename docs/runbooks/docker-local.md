# Docker Local Runbook

Milestone 13 adds first-pass Dockerization for local container-based development.

## What is containerized

- `postgres`: PostgreSQL 16
- `api`: FastAPI backend on port `8000`
- `web`: React dashboard served by Nginx on port `3000`

## Manual actions

1. Install Docker Desktop for Mac if it is not already installed.
2. Start Docker Desktop before running any Docker commands.

## Build and start

From the repository root:

```bash
docker compose up --build
```

## Run the database migration

In a new terminal:

```bash
docker compose run --rm api alembic -c /app/alembic.ini upgrade head
```

## Seed reference data

In a new terminal:

```bash
docker compose exec -T postgres psql -U retailiq_user -d retailiq < sql/seeds/001_reference_data.sql
```

## Open the app

- Frontend: `http://localhost:3000`
- API docs: `http://localhost:8000/docs`
- API dashboard summary: `http://localhost:8000/api/v1/dashboard/summary`

## Stop containers

```bash
docker compose down
```

To also remove the database volume:

```bash
docker compose down -v
```
