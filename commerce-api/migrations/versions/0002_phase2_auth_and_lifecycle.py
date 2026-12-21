"""Phase 2: revoked_tokens, dishes.is_available, orders lifecycle & status_updated_at.

Revision ID: 0002_phase2_auth_and_lifecycle
Revises: 0001_initial_schema
Create Date: 2026-12-21
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_auth_and_lifecycle"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. JWT revocation registry for genuine logout invalidation.
    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_revoked_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("jti", name=op.f("pk_revoked_tokens")),
    )
    op.create_index(op.f("ix_revoked_tokens_user_id"), "revoked_tokens", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_revoked_tokens_expires_at"), "revoked_tokens", ["expires_at"], unique=False
    )

    # 2. Dish availability flag for real unavailability validation during cart/checkout.
    op.add_column(
        "dishes",
        sa.Column("is_available", sa.Boolean(), server_default="true", nullable=False),
    )

    # 3. Orders: status_updated_at + Phase 2 lifecycle CHECK constraints.
    op.add_column(
        "orders",
        sa.Column(
            "status_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_orders_status_updated_at"), "orders", ["status_updated_at"], unique=False
    )

    op.drop_constraint(op.f("ck_orders_status_allowed"), "orders", type_="check")
    op.execute(
        """
        UPDATE orders
        SET status = CASE status
            WHEN 'confirmed' THEN 'PLACED'
            WHEN 'preparing' THEN 'PREPARING'
            WHEN 'out_for_delivery' THEN 'OUT_FOR_DELIVERY'
            WHEN 'delivered' THEN 'DELIVERED'
            WHEN 'cancelled' THEN 'CANCELLED'
            ELSE status
        END
        """
    )
    op.alter_column("orders", "status", server_default="PLACED")
    op.create_check_constraint(
        "status_allowed",
        "orders",
        "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
    )

    # 4. Order status history CHECK constraints aligned to Phase 2 lifecycle.
    op.drop_constraint(
        op.f("ck_order_status_history_previous_status_allowed"),
        "order_status_history",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_order_status_history_new_status_allowed"),
        "order_status_history",
        type_="check",
    )
    op.execute(
        """
        UPDATE order_status_history
        SET previous_status = CASE previous_status
                WHEN 'confirmed' THEN 'PLACED'
                WHEN 'preparing' THEN 'PREPARING'
                WHEN 'out_for_delivery' THEN 'OUT_FOR_DELIVERY'
                WHEN 'delivered' THEN 'DELIVERED'
                WHEN 'cancelled' THEN 'CANCELLED'
                ELSE previous_status
            END,
            new_status = CASE new_status
                WHEN 'confirmed' THEN 'PLACED'
                WHEN 'preparing' THEN 'PREPARING'
                WHEN 'out_for_delivery' THEN 'OUT_FOR_DELIVERY'
                WHEN 'delivered' THEN 'DELIVERED'
                WHEN 'cancelled' THEN 'CANCELLED'
                ELSE new_status
            END
        """
    )
    op.create_check_constraint(
        "previous_status_allowed",
        "order_status_history",
        "previous_status IS NULL OR previous_status IN "
        "('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
    )
    op.create_check_constraint(
        "new_status_allowed",
        "order_status_history",
        "new_status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_order_status_history_new_status_allowed"),
        "order_status_history",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_order_status_history_previous_status_allowed"),
        "order_status_history",
        type_="check",
    )
    op.execute(
        """
        UPDATE order_status_history
        SET previous_status = CASE previous_status
                WHEN 'PLACED' THEN 'confirmed'
                WHEN 'ACCEPTED' THEN 'confirmed'
                WHEN 'PREPARING' THEN 'preparing'
                WHEN 'OUT_FOR_DELIVERY' THEN 'out_for_delivery'
                WHEN 'DELIVERED' THEN 'delivered'
                WHEN 'CANCELLED' THEN 'cancelled'
                ELSE previous_status
            END,
            new_status = CASE new_status
                WHEN 'PLACED' THEN 'confirmed'
                WHEN 'ACCEPTED' THEN 'confirmed'
                WHEN 'PREPARING' THEN 'preparing'
                WHEN 'OUT_FOR_DELIVERY' THEN 'out_for_delivery'
                WHEN 'DELIVERED' THEN 'delivered'
                WHEN 'CANCELLED' THEN 'cancelled'
                ELSE new_status
            END
        """
    )
    op.create_check_constraint(
        "previous_status_allowed",
        "order_status_history",
        "previous_status IS NULL OR previous_status IN "
        "('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
    )
    op.create_check_constraint(
        "new_status_allowed",
        "order_status_history",
        "new_status IN ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
    )

    op.drop_constraint(op.f("ck_orders_status_allowed"), "orders", type_="check")
    op.execute(
        """
        UPDATE orders
        SET status = CASE status
            WHEN 'PLACED' THEN 'confirmed'
            WHEN 'ACCEPTED' THEN 'confirmed'
            WHEN 'PREPARING' THEN 'preparing'
            WHEN 'OUT_FOR_DELIVERY' THEN 'out_for_delivery'
            WHEN 'DELIVERED' THEN 'delivered'
            WHEN 'CANCELLED' THEN 'cancelled'
            ELSE status
        END
        """
    )
    op.alter_column("orders", "status", server_default="confirmed")
    op.create_check_constraint(
        "status_allowed",
        "orders",
        "status IN ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
    )

    op.drop_index(op.f("ix_orders_status_updated_at"), table_name="orders")
    op.drop_column("orders", "status_updated_at")
    op.drop_column("dishes", "is_available")

    op.drop_index(op.f("ix_revoked_tokens_expires_at"), table_name="revoked_tokens")
    op.drop_index(op.f("ix_revoked_tokens_user_id"), table_name="revoked_tokens")
    op.drop_table("revoked_tokens")
