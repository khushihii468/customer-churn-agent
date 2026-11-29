from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from retailiq_api.db.base import Base


def test_only_churn_tables_are_in_active_metadata() -> None:
    assert set(Base.metadata.tables) == {"customers", "scoring_runs", "churn_predictions"}


def test_migrations_preserve_legacy_tables_without_proposing_drops(database):
    config = Config(str(Path(__file__).resolve().parents[3] / "alembic.ini"))
    with database.connect() as connection:
        assert {"orders", "inventory_snapshots", "price_actions"} <= set(inspect(connection).get_table_names())
        config.attributes["connection"] = connection
        command.check(config)
