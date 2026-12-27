"""User-scoped repository for Genie conversations, messages, tool events, and pending actions."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.conversations.models import (
    Conversation,
    ConversationMessage,
    ConversationToolEvent,
    PendingOrderAction,
)

ACTIVE_APPROVAL_STATES = (
    "AWAITING_BUDGET_APPROVAL",
    "AWAITING_HIGH_VALUE_APPROVAL",
    "AWAITING_ORDER_CONFIRMATION",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def release_idle_transaction(session: Session) -> None:
    """End a clean read-only transaction so its DBAPI connection returns to the pool.

    Commits instead of rolling back so `expire_on_commit=False` preserves loaded ORM
    attributes without extra SELECTs or DetachedInstanceError during long LLM/MCP awaits.
    """
    if session.in_transaction() and not (session.new or session.dirty or session.deleted):
        session.commit()


def create_conversation(
    session: Session, *, user_id: uuid.UUID, title: str = "New Order Chat"
) -> Conversation:
    conv = Conversation(user_id=user_id, title=title[:160], status="active", state="IDLE", context_json={})
    session.add(conv)
    session.flush()
    session.refresh(conv)
    session.commit()
    return conv


def get_user_conversation(
    session: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID, with_details: bool = False
) -> Conversation | None:
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
        Conversation.status != "deleted",
    )
    if with_details:
        stmt = stmt.options(
            joinedload(Conversation.messages),
            joinedload(Conversation.tool_events),
            joinedload(Conversation.pending_actions),
        )
    return session.execute(stmt).unique().scalar_one_or_none()


def list_user_conversations(
    session: Session, *, user_id: uuid.UUID, limit: int = 30
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user_id, Conversation.status != "deleted")
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


def rename_conversation(session: Session, conv: Conversation, title: str) -> Conversation:
    conv.title = title.strip()[:160]
    conv.updated_at = _utc_now()
    session.flush()
    session.refresh(conv)
    session.commit()
    return conv


def soft_delete_conversation(session: Session, conv: Conversation) -> None:
    conv.status = "deleted"
    conv.state = "IDLE"
    conv.updated_at = _utc_now()
    session.execute(
        update(PendingOrderAction)
        .where(
            PendingOrderAction.conversation_id == conv.id,
            PendingOrderAction.approval_state.in_(ACTIVE_APPROVAL_STATES),
        )
        .values(approval_state="INVALIDATED", updated_at=_utc_now())
    )
    session.commit()


def add_message(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    metadata: dict | None = None,
) -> ConversationMessage:
    msg = ConversationMessage(
        conversation_id=conversation_id,
        role=role,
        content=content,
        message_metadata=metadata or {},
    )
    session.add(msg)
    session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(updated_at=_utc_now())
    )
    session.flush()
    session.refresh(msg)
    session.commit()
    return msg


def list_recent_messages(
    session: Session, *, conversation_id: uuid.UUID, limit: int = 20
) -> list[ConversationMessage]:
    stmt = (
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(limit)
    )
    rows = list(session.execute(stmt).scalars().all())
    rows.reverse()
    return rows


def record_tool_event(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID | None,
    tool_name: str,
    input_summary: dict,
    output_summary: dict,
    execution_status: str,
    execution_time_ms: int,
) -> ConversationToolEvent:
    ev = ConversationToolEvent(
        conversation_id=conversation_id,
        message_id=message_id,
        tool_name=tool_name,
        input_summary=input_summary,
        output_summary=output_summary,
        execution_status=execution_status,
        execution_time_ms=max(0, execution_time_ms),
    )
    session.add(ev)
    session.flush()
    session.refresh(ev)
    session.commit()
    return ev


def get_active_pending_action(
    session: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> PendingOrderAction | None:
    stmt = (
        select(PendingOrderAction)
        .where(
            PendingOrderAction.user_id == user_id,
            PendingOrderAction.conversation_id == conversation_id,
            PendingOrderAction.approval_state.in_(ACTIVE_APPROVAL_STATES),
        )
        .order_by(PendingOrderAction.created_at.desc())
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def invalidate_pending_actions(
    session: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> int:
    res = session.execute(
        update(PendingOrderAction)
        .where(
            PendingOrderAction.user_id == user_id,
            PendingOrderAction.conversation_id == conversation_id,
            PendingOrderAction.approval_state.in_(ACTIVE_APPROVAL_STATES),
        )
        .values(approval_state="INVALIDATED", updated_at=_utc_now())
    )
    session.commit()
    return int(res.rowcount or 0)


def create_pending_action(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    encrypted_confirmation_id: str,
    confirmation_reference: str,
    approval_state: str,
    preview_summary: dict,
    expires_at: datetime,
) -> PendingOrderAction:
    invalidate_pending_actions(session, user_id=user_id, conversation_id=conversation_id)
    action = PendingOrderAction(
        conversation_id=conversation_id,
        user_id=user_id,
        encrypted_confirmation_id=encrypted_confirmation_id,
        confirmation_reference=confirmation_reference,
        approval_state=approval_state,
        preview_summary=preview_summary,
        expires_at=expires_at,
    )
    session.add(action)
    session.flush()
    session.refresh(action)
    session.commit()
    return action


def update_conversation_state(
    session: Session,
    conv: Conversation,
    *,
    state: str,
    context_updates: dict | None = None,
) -> None:
    conv.state = state
    if context_updates:
        merged = dict(conv.context_json or {})
        merged.update(context_updates)
        conv.context_json = merged
    conv.updated_at = _utc_now()
    session.flush()
    session.refresh(conv)
    session.commit()
