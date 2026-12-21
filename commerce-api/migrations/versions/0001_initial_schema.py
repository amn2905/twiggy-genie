"""Initial Twiggy Genie PostgreSQL schema (11 tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-21
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    # 2. user_profiles
    op.create_table(
        "user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("default_address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=64), nullable=True),
        sa.Column("lat", sa.Double(), nullable=True),
        sa.Column("lng", sa.Double(), nullable=True),
        sa.Column("diet", sa.String(length=16), server_default="veg", nullable=False),
        sa.Column(
            "allergens",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("default_budget", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "diet IN ('veg', 'nonveg', 'jain', 'eggetarian')",
            name=op.f("ck_user_profiles_diet_allowed"),
        ),
        sa.CheckConstraint(
            "default_budget IS NULL OR default_budget > 0",
            name=op.f("ck_user_profiles_default_budget_positive"),
        ),
        sa.CheckConstraint(
            "lat IS NULL OR (lat >= -90 AND lat <= 90)",
            name=op.f("ck_user_profiles_lat_range"),
        ),
        sa.CheckConstraint(
            "lng IS NULL OR (lng >= -180 AND lng <= 180)",
            name=op.f("ck_user_profiles_lng_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_profiles")),
        sa.UniqueConstraint("user_id", name=op.f("uq_user_profiles_user_id")),
    )
    op.create_index(op.f("ix_user_profiles_city"), "user_profiles", ["city"], unique=False)
    op.create_index(op.f("ix_user_profiles_user_id"), "user_profiles", ["user_id"], unique=True)

    # 3. mcp_tokens (scoped revocable bearer tokens; issuance endpoints added in later phase)
    op.create_table(
        "mcp_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "scopes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='["mcp:read", "mcp:order"]',
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mcp_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcp_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_mcp_tokens_token_hash")),
    )
    op.create_index(op.f("ix_mcp_tokens_expires_at"), "mcp_tokens", ["expires_at"], unique=False)
    op.create_index(op.f("ix_mcp_tokens_user_id"), "mcp_tokens", ["user_id"], unique=False)

    # 4. restaurants
    op.create_table(
        "restaurants",
        sa.Column("id", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("city", sa.String(length=64), nullable=False),
        sa.Column("cuisine", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("lat", sa.Double(), nullable=False),
        sa.Column("lng", sa.Double(), nullable=False),
        sa.Column("rating", sa.Numeric(precision=2, scale=1), nullable=False),
        sa.Column("open_hours", sa.String(length=32), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("price_band", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("lat >= -90 AND lat <= 90", name=op.f("ck_restaurants_lat_range")),
        sa.CheckConstraint("lng >= -180 AND lng <= 180", name=op.f("ck_restaurants_lng_range")),
        sa.CheckConstraint(
            "rating >= 0 AND rating <= 5", name=op.f("ck_restaurants_rating_range")
        ),
        sa.CheckConstraint(
            "price_band >= 1 AND price_band <= 4", name=op.f("ck_restaurants_price_band_range")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_restaurants")),
    )
    op.create_index(op.f("ix_restaurants_city"), "restaurants", ["city"], unique=False)
    op.create_index(op.f("ix_restaurants_cuisine"), "restaurants", ["cuisine"], unique=False)
    op.create_index(op.f("ix_restaurants_is_open"), "restaurants", ["is_open"], unique=False)
    op.create_index(op.f("ix_restaurants_name"), "restaurants", ["name"], unique=False)
    op.create_index(op.f("ix_restaurants_rating"), "restaurants", ["rating"], unique=False)
    op.create_index(
        "ix_restaurants_city_cuisine_open",
        "restaurants",
        ["city", "cuisine", "is_open"],
        unique=False,
    )

    # 5. dishes
    op.create_table(
        "dishes",
        sa.Column("id", sa.String(length=16), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("veg_type", sa.String(length=16), nullable=True),
        sa.Column("jain_friendly", sa.Boolean(), nullable=True),
        sa.Column("spice_level", sa.SmallInteger(), nullable=True),
        sa.Column("allergens", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("prep_minutes", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Numeric(precision=2, scale=1), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "veg_type IS NULL OR veg_type IN ('veg', 'egg', 'nonveg')",
            name=op.f("ck_dishes_veg_type_allowed"),
        ),
        sa.CheckConstraint(
            "jain_friendly IS NULL OR NOT jain_friendly OR veg_type = 'veg'",
            name=op.f("ck_dishes_jain_requires_veg"),
        ),
        sa.CheckConstraint(
            "spice_level IS NULL OR (spice_level >= 0 AND spice_level <= 5)",
            name=op.f("ck_dishes_spice_level_range"),
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_dishes_price_positive")),
        sa.CheckConstraint("prep_minutes > 0", name=op.f("ck_dishes_prep_minutes_positive")),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name=op.f("ck_dishes_rating_range")),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_dishes_restaurant_id_restaurants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dishes")),
    )
    op.create_index(op.f("ix_dishes_jain_friendly"), "dishes", ["jain_friendly"], unique=False)
    op.create_index(op.f("ix_dishes_name"), "dishes", ["name"], unique=False)
    op.create_index(op.f("ix_dishes_restaurant_id"), "dishes", ["restaurant_id"], unique=False)
    op.create_index(op.f("ix_dishes_veg_type"), "dishes", ["veg_type"], unique=False)
    op.create_index(
        "ix_dishes_restaurant_price", "dishes", ["restaurant_id", "price"], unique=False
    )
    op.create_index(
        "ix_dishes_restaurant_spice", "dishes", ["restaurant_id", "spice_level"], unique=False
    )
    op.create_index(
        "ix_dishes_restaurant_veg_jain",
        "dishes",
        ["restaurant_id", "veg_type", "jain_friendly"],
        unique=False,
    )

    # 6. carts
    op.create_table(
        "carts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'converted', 'abandoned')",
            name=op.f("ck_carts_status_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_carts_restaurant_id_restaurants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_carts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_carts")),
    )
    op.create_index(op.f("ix_carts_restaurant_id"), "carts", ["restaurant_id"], unique=False)
    op.create_index(op.f("ix_carts_user_id"), "carts", ["user_id"], unique=False)
    op.create_index(
        "uq_carts_user_active",
        "carts",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    # 7. cart_items
    op.create_table(
        "cart_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cart_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dish_id", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity >= 1 AND quantity <= 50", name=op.f("ck_cart_items_quantity_range")
        ),
        sa.CheckConstraint("unit_price > 0", name=op.f("ck_cart_items_unit_price_positive")),
        sa.ForeignKeyConstraint(
            ["cart_id"],
            ["carts.id"],
            name=op.f("fk_cart_items_cart_id_carts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes.id"],
            name=op.f("fk_cart_items_dish_id_dishes"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cart_items")),
        sa.UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_id_dish_id"),
    )
    op.create_index(op.f("ix_cart_items_cart_id"), "cart_items", ["cart_id"], unique=False)
    op.create_index(op.f("ix_cart_items_dish_id"), "cart_items", ["dish_id"], unique=False)

    # 8. order_confirmations
    op.create_table(
        "order_confirmations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cart_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("confirmation_id_hash", sa.String(length=64), nullable=False),
        sa.Column("cart_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("cart_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("subtotal", sa.Integer(), nullable=False),
        sa.Column("delivery_fee", sa.Integer(), server_default="0", nullable=False),
        sa.Column("service_fee", sa.Integer(), server_default="0", nullable=False),
        sa.Column("quoted_total", sa.Integer(), nullable=False),
        sa.Column("eta_minutes", sa.Integer(), nullable=True),
        sa.Column("delivery_address", sa.Text(), nullable=True),
        sa.Column("saved_budget_at_preview", sa.Integer(), nullable=True),
        sa.Column(
            "requires_budget_override", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "budget_override_approved", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("budget_override_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("budget_override_approved_total", sa.Integer(), nullable=True),
        sa.Column(
            "requires_high_value_confirm", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("high_value_approved", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("high_value_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("high_value_approved_total", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "subtotal > 0", name=op.f("ck_order_confirmations_subtotal_positive")
        ),
        sa.CheckConstraint(
            "delivery_fee >= 0", name=op.f("ck_order_confirmations_delivery_fee_non_negative")
        ),
        sa.CheckConstraint(
            "service_fee >= 0", name=op.f("ck_order_confirmations_service_fee_non_negative")
        ),
        sa.CheckConstraint(
            "quoted_total = subtotal + delivery_fee + service_fee",
            name=op.f("ck_order_confirmations_quoted_total_matches"),
        ),
        sa.CheckConstraint(
            "eta_minutes IS NULL OR eta_minutes > 0",
            name=op.f("ck_order_confirmations_eta_positive"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'consumed', 'expired', 'invalidated')",
            name=op.f("ck_order_confirmations_status_allowed"),
        ),
        sa.CheckConstraint(
            "NOT budget_override_approved OR "
            "(budget_override_approved_at IS NOT NULL AND budget_override_approved_total = quoted_total)",
            name=op.f("ck_order_confirmations_budget_override_approval_bound"),
        ),
        sa.CheckConstraint(
            "NOT high_value_approved OR "
            "(high_value_approved_at IS NOT NULL AND high_value_approved_total = quoted_total)",
            name=op.f("ck_order_confirmations_high_value_approval_bound"),
        ),
        sa.ForeignKeyConstraint(
            ["cart_id"],
            ["carts.id"],
            name=op.f("fk_order_confirmations_cart_id_carts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_order_confirmations_restaurant_id_restaurants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_order_confirmations_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_confirmations")),
        sa.UniqueConstraint(
            "confirmation_id_hash", name=op.f("uq_order_confirmations_confirmation_id_hash")
        ),
    )
    op.create_index(
        op.f("ix_order_confirmations_cart_id"), "order_confirmations", ["cart_id"], unique=False
    )
    op.create_index(
        op.f("ix_order_confirmations_expires_at"),
        "order_confirmations",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_order_confirmations_user_id"), "order_confirmations", ["user_id"], unique=False
    )
    op.create_index(
        "ix_order_confirmations_user_status",
        "order_confirmations",
        ["user_id", "status"],
        unique=False,
    )

    # 9. orders
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("confirmation_id_ref", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="confirmed", nullable=False),
        sa.Column("subtotal", sa.Integer(), nullable=False),
        sa.Column("delivery_fee", sa.Integer(), server_default="0", nullable=False),
        sa.Column("service_fee", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_amount", sa.Integer(), nullable=False),
        sa.Column("delivery_address", sa.Text(), nullable=False),
        sa.Column("estimated_delivery_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("eta_minutes", sa.Integer(), nullable=True),
        sa.Column("budget_override_used", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("high_value_confirmed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
            name=op.f("ck_orders_status_allowed"),
        ),
        sa.CheckConstraint("subtotal > 0", name=op.f("ck_orders_subtotal_positive")),
        sa.CheckConstraint(
            "delivery_fee >= 0", name=op.f("ck_orders_delivery_fee_non_negative")
        ),
        sa.CheckConstraint(
            "service_fee >= 0", name=op.f("ck_orders_service_fee_non_negative")
        ),
        sa.CheckConstraint(
            "total_amount = subtotal + delivery_fee + service_fee",
            name=op.f("ck_orders_total_amount_matches"),
        ),
        sa.CheckConstraint(
            "eta_minutes IS NULL OR eta_minutes > 0", name=op.f("ck_orders_eta_positive")
        ),
        sa.ForeignKeyConstraint(
            ["confirmation_id_ref"],
            ["order_confirmations.id"],
            name=op.f("fk_orders_confirmation_id_ref_order_confirmations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_orders_restaurant_id_restaurants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_orders_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint(
            "confirmation_id_ref", name=op.f("uq_orders_confirmation_id_ref")
        ),
        sa.UniqueConstraint("order_number", name=op.f("uq_orders_order_number")),
    )
    op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=True)
    op.create_index(op.f("ix_orders_restaurant_id"), "orders", ["restaurant_id"], unique=False)
    op.create_index(op.f("ix_orders_status"), "orders", ["status"], unique=False)
    op.create_index(op.f("ix_orders_user_id"), "orders", ["user_id"], unique=False)
    op.create_index("ix_orders_user_status", "orders", ["user_id", "status"], unique=False)

    # 10. order_items
    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dish_id", sa.String(length=16), nullable=False),
        sa.Column("dish_name_snapshot", sa.String(length=160), nullable=False),
        sa.Column("veg_type_snapshot", sa.String(length=16), nullable=True),
        sa.Column("jain_friendly_snapshot", sa.Boolean(), nullable=True),
        sa.Column("allergens_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("total_price", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_order_items_quantity_positive")),
        sa.CheckConstraint("unit_price > 0", name=op.f("ck_order_items_unit_price_positive")),
        sa.CheckConstraint(
            "total_price = unit_price * quantity", name=op.f("ck_order_items_total_price_matches")
        ),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes.id"],
            name=op.f("fk_order_items_dish_id_dishes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
    )
    op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)

    # 11. order_status_history
    op.create_table(
        "order_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_status", sa.String(length=24), nullable=True),
        sa.Column("new_status", sa.String(length=24), nullable=False),
        sa.Column("actor", sa.String(length=24), server_default="system", nullable=False),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
            name=op.f("ck_order_status_history_previous_status_allowed"),
        ),
        sa.CheckConstraint(
            "new_status IN ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
            name=op.f("ck_order_status_history_new_status_allowed"),
        ),
        sa.CheckConstraint(
            "actor IN ('user', 'system', 'simulator')",
            name=op.f("ck_order_status_history_actor_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_status_history_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_status_history")),
    )
    op.create_index(
        "ix_order_status_history_order_changed",
        "order_status_history",
        ["order_id", "changed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_order_status_history_order_changed", table_name="order_status_history")
    op.drop_table("order_status_history")
    op.drop_index(op.f("ix_order_items_order_id"), table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_user_status", table_name="orders")
    op.drop_index(op.f("ix_orders_user_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_status"), table_name="orders")
    op.drop_index(op.f("ix_orders_restaurant_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_number"), table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_order_confirmations_user_status", table_name="order_confirmations")
    op.drop_index(op.f("ix_order_confirmations_user_id"), table_name="order_confirmations")
    op.drop_index(op.f("ix_order_confirmations_expires_at"), table_name="order_confirmations")
    op.drop_index(op.f("ix_order_confirmations_cart_id"), table_name="order_confirmations")
    op.drop_table("order_confirmations")
    op.drop_index(op.f("ix_cart_items_dish_id"), table_name="cart_items")
    op.drop_index(op.f("ix_cart_items_cart_id"), table_name="cart_items")
    op.drop_table("cart_items")
    op.drop_index("uq_carts_user_active", table_name="carts")
    op.drop_index(op.f("ix_carts_user_id"), table_name="carts")
    op.drop_index(op.f("ix_carts_restaurant_id"), table_name="carts")
    op.drop_table("carts")
    op.drop_index("ix_dishes_restaurant_veg_jain", table_name="dishes")
    op.drop_index("ix_dishes_restaurant_spice", table_name="dishes")
    op.drop_index("ix_dishes_restaurant_price", table_name="dishes")
    op.drop_index(op.f("ix_dishes_veg_type"), table_name="dishes")
    op.drop_index(op.f("ix_dishes_restaurant_id"), table_name="dishes")
    op.drop_index(op.f("ix_dishes_name"), table_name="dishes")
    op.drop_index(op.f("ix_dishes_jain_friendly"), table_name="dishes")
    op.drop_table("dishes")
    op.drop_index("ix_restaurants_city_cuisine_open", table_name="restaurants")
    op.drop_index(op.f("ix_restaurants_rating"), table_name="restaurants")
    op.drop_index(op.f("ix_restaurants_name"), table_name="restaurants")
    op.drop_index(op.f("ix_restaurants_is_open"), table_name="restaurants")
    op.drop_index(op.f("ix_restaurants_cuisine"), table_name="restaurants")
    op.drop_index(op.f("ix_restaurants_city"), table_name="restaurants")
    op.drop_table("restaurants")
    op.drop_index(op.f("ix_mcp_tokens_user_id"), table_name="mcp_tokens")
    op.drop_index(op.f("ix_mcp_tokens_expires_at"), table_name="mcp_tokens")
    op.drop_table("mcp_tokens")
    op.drop_index(op.f("ix_user_profiles_user_id"), table_name="user_profiles")
    op.drop_index(op.f("ix_user_profiles_city"), table_name="user_profiles")
    op.drop_table("user_profiles")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
