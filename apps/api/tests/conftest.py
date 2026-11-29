from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.fixture
def database():
    url = os.environ.get("RETAILIQ_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set RETAILIQ_TEST_DATABASE_URL to run against PostgreSQL.")

    admin = create_engine(url)
    schema = f"churn_test_{uuid4().hex}"
    with admin.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        config = Config(str(Path(__file__).resolve().parents[3] / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "20260714_01")
            connection.execute(text(
                "INSERT INTO customers (customer_id, email) VALUES (12347, 'legacy@example.test')"
            ))
            command.upgrade(config, "head")
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()
