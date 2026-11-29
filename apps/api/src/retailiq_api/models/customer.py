from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from retailiq_api.db.base import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_email", "email"),
        UniqueConstraint("source", "source_customer_id", name="uq_customers_source_id"),
        CheckConstraint(
            "(source IS NULL) = (source_customer_id IS NULL)", name="ck_customers_source_pair",
        ),
        CheckConstraint("email IS NOT NULL OR source IS NOT NULL", name="ck_customers_identity"),
    )

    customer_id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    source: Mapped[str | None] = mapped_column(String(64))
    source_customer_id: Mapped[str | None] = mapped_column(String(64))
    country_code: Mapped[str | None] = mapped_column(String(2))
    acquisition_channel: Mapped[str | None] = mapped_column(String(50))
    device_preference: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
