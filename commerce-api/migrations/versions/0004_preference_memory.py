"""Add user_preferences table and preference_learning_enabled toggle on user_profiles.

Revision ID: 0004_preference_memory
Revises: 0003_group_orders_and_language
Create Date: 2026-12-27
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_preference_memory"
down_revision: Union[str, Sequence[str], None] = "0003_group_orders_and_language"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column(
            "preference_learning_enabled",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
    )

    op.create_table(
        "user_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("normalized_key", sa.String(length=160), nullable=False),
        sa.Column(
            "value",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.String(length=24),
            server_default="explicit",
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), server_default="1.0", nullable=False),
        sa.Column("evidence_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("evidence_summary", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
            "category IN ("
            "'preferred_cuisine', 'frequent_dish', 'preferred_restaurant', "
            "'typical_spending', 'preferred_portion', 'preferred_spice', "
            "'preferred_time', 'explicit_preference', 'disliked_item', "
            "'avoided_restaurant'"
            ")",
            name=op.f("ck_user_preferences_category_allowed"),
        ),
        sa.CheckConstraint(
            "source IN ('explicit', 'order_history', 'inferred')",
            name=op.f("ck_user_preferences_source_allowed"),
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name=op.f("ck_user_preferences_confidence_range"),
        ),
        sa.CheckConstraint(
            "evidence_count >= 0",
            name=op.f("ck_user_preferences_evidence_count_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_preferences")),
        sa.UniqueConstraint(
            "user_id",
            "category",
            "normalized_key",
            name="uq_user_preferences_owner_cat_key",
        ),
    )
    op.create_index(op.f("ix_user_preferences_user_id"), "user_preferences", ["user_id"], unique=False)
    op.create_index(op.f("ix_user_preferences_expires_at"), "user_preferences", ["expires_at"], unique=False)
    op.create_index("ix_user_preferences_user_active", "user_preferences", ["user_id", "is_active"], unique=False)
    op.create_index("ix_user_preferences_user_cat", "user_preferences", ["user_id", "category"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_user_preferences_user_cat", table_name="user_preferences")
    op.drop_index("ix_user_preferences_user_active", table_name="user_preferences")
    op.drop_index(op.f("ix_user_preferences_expires_at"), table_name="user_preferences")
    op.drop_index(op.f("ix_user_preferences_user_id"), table_name="user_preferences")
    op.drop_table("user_preferences")
    op.drop_column("user_profiles", "preference_learning_enabled")
