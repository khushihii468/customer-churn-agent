from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Import model modules so Alembic can discover metadata.
from retailiq_api.models import behavior, catalog, customer, order, pricing  # noqa: E402,F401
