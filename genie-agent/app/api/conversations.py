"""User-scoped conversation management REST endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedSession, get_authenticated_session, get_db
from app.conversations import repository as repo
from app.conversations.schemas import (
    ConversationDetail,
    ConversationRenameRequest,
    ConversationSummary,
    MessageItem,
    PendingActionSummary,
    ToolEventItem,
)
from app.conversations.service import expire_if_stale

router = APIRouter(prefix="/api/genie/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db),
) -> list[ConversationSummary]:
    rows = repo.list_user_conversations(db, user_id=auth.user.user_id)
    return [ConversationSummary.model_validate(r) for r in rows]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db),
) -> ConversationDetail:
    conv = repo.get_user_conversation(
        db, user_id=auth.user.user_id, conversation_id=conversation_id, with_details=True
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."}},
        )

    active_pending = expire_if_stale(
        db, repo.get_active_pending_action(db, user_id=auth.user.user_id, conversation_id=conv.id)
    )
    pending_summary = (
        PendingActionSummary(
            confirmation_reference=active_pending.confirmation_reference,
            approval_state=active_pending.approval_state,
            preview_summary=active_pending.preview_summary,
            expires_at=active_pending.expires_at,
        )
        if active_pending is not None
        else None
    )

    messages = sorted(conv.messages, key=lambda m: (m.created_at, str(m.id)))
    events = sorted(conv.tool_events, key=lambda e: (e.created_at, str(e.id)))
    return ConversationDetail(
        id=conv.id,
        title=conv.title,
        status=conv.status,
        state=conv.state,
        context_json=conv.context_json,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[MessageItem.model_validate(m) for m in messages],
        tool_events=[ToolEventItem.model_validate(e) for e in events],
        pending_action=pending_summary,
    )


@router.patch("/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationRenameRequest,
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db),
) -> ConversationSummary:
    conv = repo.get_user_conversation(db, user_id=auth.user.user_id, conversation_id=conversation_id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."}},
        )
    updated = repo.rename_conversation(db, conv, payload.title)
    return ConversationSummary.model_validate(updated)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db),
) -> Response:
    conv = repo.get_user_conversation(db, user_id=auth.user.user_id, conversation_id=conversation_id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."}},
        )
    repo.soft_delete_conversation(db, conv)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
