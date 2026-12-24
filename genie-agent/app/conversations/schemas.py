"""Pydantic v2 schemas for Genie Agent conversations and chat streaming."""

from __future__ import annotations

import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatStreamRequest(BaseModel):
    """POST /api/genie/chat/stream request payload (identity comes from JWT only)."""

    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=10000)
    client_request_id: str | None = Field(default=None, max_length=64)
    language_preference: Literal["auto", "en", "hi", "hinglish"] | None = None
    input_mode: Literal["text", "voice"] = "text"
    stt_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: str
    state: str
    created_at: datetime
    updated_at: datetime


class MessageItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    message_metadata: dict
    created_at: datetime


class ToolEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tool_name: str
    input_summary: dict
    output_summary: dict
    execution_status: str
    execution_time_ms: int
    created_at: datetime


class PendingActionSummary(BaseModel):
    """Safe frontend-facing summary of a pending order action (no raw confirmation_id)."""

    confirmation_reference: str
    approval_state: str
    preview_summary: dict
    expires_at: datetime


class ConversationDetail(ConversationSummary):
    context_json: dict
    messages: list[MessageItem]
    tool_events: list[ToolEventItem]
    pending_action: PendingActionSummary | None = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
