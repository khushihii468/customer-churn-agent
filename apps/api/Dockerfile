FROM python:3.12-slim AS build

WORKDIR /app/apps/api
RUN python -m pip install --no-cache-dir uv==0.9.5
COPY apps/api/pyproject.toml apps/api/uv.lock apps/api/README.md ./
COPY apps/api/src ./src
RUN uv sync --locked --no-dev --no-editable --no-cache

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/apps/api/.venv/bin:$PATH"
WORKDIR /app

COPY --from=build /app/apps/api/.venv /app/apps/api/.venv
COPY alembic.ini ./
COPY alembic ./alembic

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "retailiq_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS bootstrap
COPY demo /app/demo
