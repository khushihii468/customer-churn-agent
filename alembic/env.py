from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from retailiq_api.core.config import get_settings
from retailiq_api.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# These tables remain in existing databases and in the original migration.
# Their absent ORM models must not turn into proposed DROP TABLE operations.
legacy_tables = {
    "categories", "competitor_prices", "event_types", "inventory_snapshots", "order_items",
    "orders", "price_actions", "products", "returns", "session_events", "sessions",
}


def include_name(name, kind, _parents):
    return kind != "table" or name not in legacy_tables


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        migrate(connection)
        return

    engine = create_engine(get_settings().database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        migrate(connection)


def migrate(connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, compare_type=True,
        include_name=include_name,
    )

    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

