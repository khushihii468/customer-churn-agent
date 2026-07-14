API_DIR=apps/api

.PHONY: api-install api-run api-test api-lint db-migrate db-seed

api-install:
	cd $(API_DIR) && uv sync --dev

api-run:
	cd $(API_DIR) && uv run uvicorn retailiq_api.main:app --app-dir src --reload --host 0.0.0.0 --port 8000

api-test:
	cd $(API_DIR) && uv run pytest

api-lint:
	cd $(API_DIR) && uv run ruff check src tests

db-migrate:
	cd $(API_DIR) && uv run alembic -c ../../alembic.ini upgrade head

db-seed:
	set -a && . ./.env && set +a && psql "postgresql://$$POSTGRES_USER:$$POSTGRES_PASSWORD@$$POSTGRES_HOST:$$POSTGRES_PORT/$$POSTGRES_DB" -f "sql/seeds/001_reference_data.sql"
