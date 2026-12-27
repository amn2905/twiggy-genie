"""High-level conversation service and clean extension point for future preference memory."""

from __future__ import annotations

import secrets
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.conversations import repository as repo
from app.conversations.crypto import ConfirmationCipher
from app.conversations.models import Conversation, PendingOrderAction


class PreferenceMemoryStore(ABC):
    """Persistent user-isolated preference memory interface (never stores or infers allergies/diet!)."""

    @abstractmethod
    async def get_hints(
        self, user_id: str, *, raw_jwt: str | None = None, user_message: str = ""
    ) -> dict[str, Any]:
        """Return optional soft hints from the user's own explicit/order-history preferences."""

    async def save_explicit(
        self,
        *,
        raw_jwt: str,
        category: str,
        value: dict[str, Any],
    ) -> tuple[bool, str]:
        return False, "UNSUPPORTED"

    async def clear(
        self,
        *,
        raw_jwt: str,
        scope: str = "all",
        category: str | None = None,
    ) -> tuple[bool, int]:
        return False, 0


class NullPreferenceMemory(PreferenceMemoryStore):
    """No-op preference memory kept for tests or explicitly disabled deployments."""

    async def get_hints(
        self, user_id: str, *, raw_jwt: str | None = None, user_message: str = ""
    ) -> dict[str, Any]:
        return {}


def make_confirmation_reference() -> str:
    """Short non-secret reference safe to show in UI/LLM/audit events."""
    return f"ref_{secrets.token_hex(6)}"


def expire_if_stale(session: Session, action: PendingOrderAction | None) -> PendingOrderAction | None:
    if action is None:
        return None
    if action.expires_at <= datetime.now(timezone.utc):
        action.approval_state = "EXPIRED"
        action.updated_at = datetime.now(timezone.utc)
        session.commit()
        return None
    return action


def save_encrypted_preview(
    session: Session,
    cipher: ConfirmationCipher,
    *,
    conversation: Conversation,
    user_id: uuid.UUID,
    raw_confirmation_id: str,
    approval_state: str,
    preview_summary: dict,
    expires_at: datetime,
) -> PendingOrderAction:
    encrypted = cipher.encrypt(raw_confirmation_id)
    ref = make_confirmation_reference()
    action = repo.create_pending_action(
        session,
        conversation_id=conversation.id,
        user_id=user_id,
        encrypted_confirmation_id=encrypted,
        confirmation_reference=ref,
        approval_state=approval_state,
        preview_summary=preview_summary,
        expires_at=expires_at,
    )
    repo.update_conversation_state(session, conversation, state=approval_state)
    return action
