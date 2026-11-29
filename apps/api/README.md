# RetailIQ API

FastAPI reads dated customer risk rankings and SHAP explanations from PostgreSQL. The public analytics endpoints serve the imported UCI Online Retail II historical demonstration runs.

Use the [local runbook](../../docs/runbooks/local-churn-dashboard.md) to start PostgreSQL, apply Alembic, import the frozen batch, and launch the API. It also lists the four analytics endpoints and the pagination parameters.

From this directory, run the API tests and lint check:

```bash
uv sync --dev
uv run pytest
uv run ruff check src tests
```

Set `RETAILIQ_TEST_DATABASE_URL` to run the PostgreSQL integration tests in isolated schemas.
