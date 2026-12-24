"""Add preferred_language to user_profiles and collaborative group ordering tables.

Revision ID: 0003_group_orders_and_language
Revises: 0002_phase2_auth_and_lifecycle
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_group_orders_and_language"
down_revision: Union[str, Sequence[str], None] = "0002_phase2_auth_and_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Persistent user language preference (auto / en / hi / hinglish).
    op.add_column(
        "user_profiles",
        sa.Column(
            "preferred_language",
            sa.String(length=16),
            server_default="auto",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_user_profiles_preferred_language_allowed"),
        "user_profiles",
        "preferred_language IN ('auto', 'en', 'hi', 'hinglish')",
    )

    # 2. group_orders
    op.create_table(
        "group_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("host_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="OPEN", nullable=False),
        sa.Column("group_budget_limit", sa.Integer(), nullable=True),
        sa.Column("participant_limit", sa.Integer(), server_default="10", nullable=False),
        sa.Column("ordering_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invite_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmation_id_ref", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("placed_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('OPEN', 'LOCKED', 'CHECKOUT_PENDING', 'PLACED', 'CANCELLED', 'EXPIRED')",
            name=op.f("ck_group_orders_status_allowed"),
        ),
        sa.CheckConstraint(
            "group_budget_limit IS NULL OR group_budget_limit > 0",
            name=op.f("ck_group_orders_group_budget_limit_positive"),
        ),
        sa.CheckConstraint(
            "participant_limit >= 2 AND participant_limit <= 50",
            name=op.f("ck_group_orders_participant_limit_range"),
        ),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"], name=op.f("fk_group_orders_host_user_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], name=op.f("fk_group_orders_restaurant_id_restaurants"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["confirmation_id_ref"], ["order_confirmations.id"], name=op.f("fk_group_orders_confirmation_id_ref_order_confirmations"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["placed_order_id"], ["orders.id"], name=op.f("fk_group_orders_placed_order_id_orders"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_orders")),
        sa.UniqueConstraint("public_id", name=op.f("uq_group_orders_public_id")),
        sa.UniqueConstraint("confirmation_id_ref", name=op.f("uq_group_orders_confirmation_id_ref")),
        sa.UniqueConstraint("placed_order_id", name=op.f("uq_group_orders_placed_order_id")),
    )
    op.create_index(op.f("ix_group_orders_public_id"), "group_orders", ["public_id"], unique=True)
    op.create_index(op.f("ix_group_orders_host_user_id"), "group_orders", ["host_user_id"], unique=False)
    op.create_index(op.f("ix_group_orders_restaurant_id"), "group_orders", ["restaurant_id"], unique=False)
    op.create_index(op.f("ix_group_orders_status"), "group_orders", ["status"], unique=False)
    op.create_index("ix_group_orders_host_status", "group_orders", ["host_user_id", "status"], unique=False)

    # 3. group_order_members
    op.create_table(
        "group_order_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("diet", sa.String(length=16), server_default="veg", nullable=False),
        sa.Column("allergens", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("role", sa.String(length=16), server_default="GUEST", nullable=False),
        sa.Column("access_token_hash", sa.String(length=64), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("diet IN ('veg', 'nonveg', 'jain', 'eggetarian')", name=op.f("ck_group_order_members_diet_allowed")),
        sa.CheckConstraint("role IN ('HOST', 'MEMBER', 'GUEST')", name=op.f("ck_group_order_members_role_allowed")),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], name=op.f("fk_group_order_members_group_order_id_group_orders"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_group_order_members_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_order_members")),
        sa.UniqueConstraint("access_token_hash", name=op.f("uq_group_order_members_access_token_hash")),
    )
    op.create_index(op.f("ix_group_order_members_group_order_id"), "group_order_members", ["group_order_id"], unique=False)
    op.create_index(op.f("ix_group_order_members_user_id"), "group_order_members", ["user_id"], unique=False)
    op.create_index("ix_group_order_members_group_user", "group_order_members", ["group_order_id", "user_id"], unique=False)

    # 4. group_order_items
    op.create_table(
        "group_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dish_id", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_snapshot", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0 AND quantity <= 50", name=op.f("ck_group_order_items_quantity_range")),
        sa.CheckConstraint("unit_price_snapshot > 0", name=op.f("ck_group_order_items_unit_price_positive")),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], name=op.f("fk_group_order_items_group_order_id_group_orders"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["group_order_members.id"], name=op.f("fk_group_order_items_member_id_group_order_members"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], name=op.f("fk_group_order_items_dish_id_dishes"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_order_items")),
    )
    op.create_index(op.f("ix_group_order_items_group_order_id"), "group_order_items", ["group_order_id"], unique=False)
    op.create_index(op.f("ix_group_order_items_member_id"), "group_order_items", ["member_id"], unique=False)
    op.create_index("ix_group_order_items_group_member", "group_order_items", ["group_order_id", "member_id"], unique=False)

    # 5. group_order_invites
    op.create_table(
        "group_order_invites",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invite_token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_limit", sa.Integer(), server_default="10", nullable=False),
        sa.Column("usage_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("usage_limit > 0 AND usage_limit <= 200", name=op.f("ck_group_order_invites_usage_limit_range")),
        sa.CheckConstraint("usage_count >= 0", name=op.f("ck_group_order_invites_usage_count_non_negative")),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], name=op.f("fk_group_order_invites_group_order_id_group_orders"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_order_invites")),
        sa.UniqueConstraint("invite_token_hash", name=op.f("uq_group_order_invites_invite_token_hash")),
    )
    op.create_index(op.f("ix_group_order_invites_group_order_id"), "group_order_invites", ["group_order_id"], unique=False)
    op.create_index("ix_group_order_invites_group_expires", "group_order_invites", ["group_order_id", "expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_group_order_invites_group_expires", table_name="group_order_invites")
    op.drop_index(op.f("ix_group_order_invites_group_order_id"), table_name="group_order_invites")
    op.drop_table("group_order_invites")

    op.drop_index("ix_group_order_items_group_member", table_name="group_order_items")
    op.drop_index(op.f("ix_group_order_items_member_id"), table_name="group_order_items")
    op.drop_index(op.f("ix_group_order_items_group_order_id"), table_name="group_order_items")
    op.drop_table("group_order_items")

    op.drop_index("ix_group_order_members_group_user", table_name="group_order_members")
    op.drop_index(op.f("ix_group_order_members_user_id"), table_name="group_order_members")
    op.drop_index(op.f("ix_group_order_members_group_order_id"), table_name="group_order_members")
    op.drop_table("group_order_members")

    op.drop_index("ix_group_orders_host_status", table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_status"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_restaurant_id"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_host_user_id"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_public_id"), table_name="group_orders")
    op.drop_table("group_orders")

    op.drop_constraint(op.f("ck_user_profiles_preferred_language_allowed"), "user_profiles", type_="check")
    op.drop_column("user_profiles", "preferred_language")
