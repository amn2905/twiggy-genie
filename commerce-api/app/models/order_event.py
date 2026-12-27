"""Durable, ordered order lifecycle event log (`public.order_events`)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utc_now


class OrderEvent(Base):
    """Durable, monotonic order event row enabling Last-Event-ID replay and dedup.

    Each row links optionally (UNIQUE) to one `order_status_history.id` so the same
    lifecycle transition can never emit duplicate events even across concurrent workers.
    """

    __tablename__ = "order_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('order.status_changed', 'order.cancelled')",
            name="event_type_allowed",
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="previous_status_allowed",
        ),
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="status_allowed",
        ),
        CheckConstraint(
            "actor IN ('user', 'system', 'simulator')",
            name="actor_allowed",
        ),
        Index("ix_order_events_order_seq", "order_id", "sequence"),
        Index("ix_order_events_user_seq", "user_id", "sequence"),
    )

    sequence: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    history_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("order_status_history.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="order.status_changed", server_default="order.status_changed"
    )
    previous_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor: Mapped[str] = mapped_column(
        String(24), nullable=False, default="system", server_default="system"
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    eta_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )
