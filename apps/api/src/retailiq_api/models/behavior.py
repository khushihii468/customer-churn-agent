from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from retailiq_api.db.base import Base


class Session(Base):
    __tablename__ = "sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.customer_id", ondelete="SET NULL"))
    session_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    session_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    device_type: Mapped[str | None] = mapped_column(String(20))
    traffic_source: Mapped[str | None] = mapped_column(String(50))
    landing_page: Mapped[str | None] = mapped_column(String(255))


class EventType(Base):
    __tablename__ = "event_types"

    event_type_id: Mapped[int] = mapped_column(primary_key=True)
    event_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)


class SessionEvent(Base):
    __tablename__ = "session_events"

    event_id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="SET NULL"),
        index=True,
    )
    event_type_id: Mapped[int] = mapped_column(
        ForeignKey("event_types.event_type_id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.product_id", ondelete="SET NULL"),
        index=True,
    )
    event_ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    page_type: Mapped[str | None] = mapped_column(String(50))
    referrer: Mapped[str | None] = mapped_column(String(255))
    search_query: Mapped[str | None] = mapped_column(Text)
    price_seen: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    discount_seen_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    position_in_list: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)
