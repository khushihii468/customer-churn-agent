from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Import model modules so Alembic can discover metadata.
from retailiq_api.models import churn, customer  # noqa: E402,F401
