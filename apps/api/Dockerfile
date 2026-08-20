FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV APP_DATA_ROOT=/app

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/pyproject.toml /app/apps/api/pyproject.toml
COPY apps/api/README.md /app/apps/api/README.md
COPY apps/api/src /app/apps/api/src

RUN python -m pip install --upgrade pip \
    && python -m pip install /app/apps/api

COPY alembic.ini /app/alembic.ini
COPY alembic /app/alembic
COPY .env.example /app/.env.example
COPY sql /app/sql
COPY data /app/data
COPY ml /app/ml

EXPOSE 8000

CMD ["uvicorn", "retailiq_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
