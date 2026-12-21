"""Initial Genie Agent conversation tables in dedicated `genie` schema.

Revision ID: g001_genie_initial
Revises:
Create Date: 2026-12-21
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "g001_genie_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "genie"


def upgrade() -> None:
    op.execute(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')

    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("state", sa.String(length=40), server_default="IDLE", nullable=False),
        sa.Column(
            "context_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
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
            "status IN ('active', 'archived', 'deleted')",
            name=op.f("ck_conversations_status_allowed"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_genie_conversations_user_id"), "conversations", ["user_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_genie_conversations_user_updated",
        "conversations",
        ["user_id", "updated_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "conversation_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "message_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant', 'system')",
            name=op.f("ck_conversation_messages_role_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            [f"{SCHEMA}.conversations.id"],
            name=op.f("fk_conversation_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_messages")),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_genie_messages_conv_created",
        "conversation_messages",
        ["conversation_id", "created_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "conversation_tool_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column(
            "input_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "output_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("execution_status", sa.String(length=16), nullable=False),
        sa.Column("execution_time_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "execution_status IN ('started', 'success', 'failed', 'blocked')",
            name=op.f("ck_conversation_tool_events_execution_status_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            [f"{SCHEMA}.conversations.id"],
            name=op.f("fk_conversation_tool_events_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            [f"{SCHEMA}.conversation_messages.id"],
            name=op.f("fk_conversation_tool_events_message_id_conversation_messages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_tool_events")),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_genie_tool_events_conv_created",
        "conversation_tool_events",
        ["conversation_id", "created_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "pending_order_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("encrypted_confirmation_id", sa.Text(), nullable=False),
        sa.Column("confirmation_reference", sa.String(length=32), nullable=False),
        sa.Column("approval_state", sa.String(length=40), nullable=False),
        sa.Column(
            "preview_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
            "approval_state IN ("
            "'AWAITING_BUDGET_APPROVAL', 'AWAITING_HIGH_VALUE_APPROVAL', "
            "'AWAITING_ORDER_CONFIRMATION', 'CONSUMED', 'INVALIDATED', 'EXPIRED', 'FAILED'"
            ")",
            name=op.f("ck_pending_order_actions_approval_state_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            [f"{SCHEMA}.conversations.id"],
            name=op.f("fk_pending_order_actions_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pending_order_actions")),
        sa.UniqueConstraint(
            "confirmation_reference",
            name=op.f("uq_pending_order_actions_confirmation_reference"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_genie_pending_order_actions_user_id"),
        "pending_order_actions",
        ["user_id"],
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_genie_pending_order_actions_expires_at"),
        "pending_order_actions",
        ["expires_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_genie_pending_user_conv",
        "pending_order_actions",
        ["user_id", "conversation_id"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_genie_pending_user_conv", table_name="pending_order_actions", schema=SCHEMA)
    op.drop_index(
        op.f("ix_genie_pending_order_actions_expires_at"),
        table_name="pending_order_actions",
        schema=SCHEMA,
    )
    op.drop_index(
        op.f("ix_genie_pending_order_actions_user_id"),
        table_name="pending_order_actions",
        schema=SCHEMA,
    )
    op.drop_table("pending_order_actions", schema=SCHEMA)
    op.drop_index("ix_genie_tool_events_conv_created", table_name="conversation_tool_events", schema=SCHEMA)
    op.drop_table("conversation_tool_events", schema=SCHEMA)
    op.drop_index("ix_genie_messages_conv_created", table_name="conversation_messages", schema=SCHEMA)
    op.drop_table("conversation_messages", schema=SCHEMA)
    op.drop_index("ix_genie_conversations_user_updated", table_name="conversations", schema=SCHEMA)
    op.drop_index(op.f("ix_genie_conversations_user_id"), table_name="conversations", schema=SCHEMA)
    op.drop_table("conversations", schema=SCHEMA)
