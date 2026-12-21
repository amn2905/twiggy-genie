"""SQLAlchemy 2.0 models for Genie Agent conversation persistence (schema: `genie`)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

GENIE_SCHEMA = "genie"

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GenieBase(DeclarativeBase):
    metadata = MetaData(schema=GENIE_SCHEMA, naming_convention=NAMING_CONVENTION)


class Conversation(GenieBase):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'archived', 'deleted')",
            name="status_allowed",
        ),
        Index("ix_genie_conversations_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="New Order Chat")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    state: Mapped[str] = mapped_column(String(40), nullable=False, default="IDLE", server_default="IDLE")
    context_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    tool_events: Mapped[list["ConversationToolEvent"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    pending_actions: Mapped[list["PendingOrderAction"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class ConversationMessage(GenieBase):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant', 'system')",
            name="role_allowed",
        ),
        Index("ix_genie_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{GENIE_SCHEMA}.conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    message_metadata: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class ConversationToolEvent(GenieBase):
    __tablename__ = "conversation_tool_events"
    __table_args__ = (
        CheckConstraint(
            "execution_status IN ('started', 'success', 'failed', 'blocked')",
            name="execution_status_allowed",
        ),
        Index("ix_genie_tool_events_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{GENIE_SCHEMA}.conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{GENIE_SCHEMA}.conversation_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    input_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    output_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    execution_status: Mapped[str] = mapped_column(String(16), nullable=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="tool_events")


class PendingOrderAction(GenieBase):
    """Stores Fernet-encrypted confirmation IDs bound to user + conversation."""

    __tablename__ = "pending_order_actions"
    __table_args__ = (
        CheckConstraint(
            "approval_state IN ("
            "'AWAITING_BUDGET_APPROVAL', 'AWAITING_HIGH_VALUE_APPROVAL', "
            "'AWAITING_ORDER_CONFIRMATION', 'CONSUMED', 'INVALIDATED', 'EXPIRED', 'FAILED'"
            ")",
            name="approval_state_allowed",
        ),
        Index("ix_genie_pending_user_conv", "user_id", "conversation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{GENIE_SCHEMA}.conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    encrypted_confirmation_id: Mapped[str] = mapped_column(Text, nullable=False)
    confirmation_reference: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    approval_state: Mapped[str] = mapped_column(String(40), nullable=False)
    preview_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="pending_actions")
