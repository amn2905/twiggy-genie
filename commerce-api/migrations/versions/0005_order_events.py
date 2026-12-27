"""Add durable order_events table for authenticated SSE live order tracking & replay.

Revision ID: 0005_order_events
Revises: 0004_preference_memory
Create Date: 2026-12-27
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_order_events"
down_revision: Union[str, Sequence[str], None] = "0004_preference_memory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "order_events",
        sa.Column("sequence", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("history_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "event_type",
            sa.String(length=40),
            server_default="order.status_changed",
            nullable=False,
        ),
        sa.Column("previous_status", sa.String(length=24), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("actor", sa.String(length=24), server_default="system", nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("eta_minutes", sa.Integer(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('order.status_changed', 'order.cancelled')",
            name=op.f("ck_order_events_event_type_allowed"),
        ),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name=op.f("ck_order_events_previous_status_allowed"),
        ),
        sa.CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name=op.f("ck_order_events_status_allowed"),
        ),
        sa.CheckConstraint(
            "actor IN ('user', 'system', 'simulator')",
            name=op.f("ck_order_events_actor_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_events_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_order_events_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["history_id"],
            ["order_status_history.id"],
            name=op.f("fk_order_events_history_id_order_status_history"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("sequence", name=op.f("pk_order_events")),
        sa.UniqueConstraint("event_id", name=op.f("uq_order_events_event_id")),
        sa.UniqueConstraint("history_id", name=op.f("uq_order_events_history_id")),
    )
    op.create_index(op.f("ix_order_events_event_id"), "order_events", ["event_id"], unique=True)
    op.create_index(op.f("ix_order_events_occurred_at"), "order_events", ["occurred_at"], unique=False)
    op.create_index("ix_order_events_order_seq", "order_events", ["order_id", "sequence"], unique=False)
    op.create_index("ix_order_events_user_seq", "order_events", ["user_id", "sequence"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_order_events_user_seq", table_name="order_events")
    op.drop_index("ix_order_events_order_seq", table_name="order_events")
    op.drop_index(op.f("ix_order_events_occurred_at"), table_name="order_events")
    op.drop_index(op.f("ix_order_events_event_id"), table_name="order_events")
    op.drop_table("order_events")
