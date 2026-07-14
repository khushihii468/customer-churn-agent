# Local Setup Runbook

1. Copy `.env.example` to `.env`.
2. Create a PostgreSQL database and user.
3. From `apps/api`, run `uv sync --dev`.
4. Run `uv run alembic -c ../../alembic.ini upgrade head`.
5. Seed `sql/seeds/001_reference_data.sql` with `psql`.
6. Start the API with `uv run uvicorn retailiq_api.main:app --app-dir src --reload`.
7. Check `/health` and `/api/v1/health/db`.

If this repo was copied or moved, rerun `uv sync --dev` to rebuild `.venv` so its interpreter path matches the current directory.
