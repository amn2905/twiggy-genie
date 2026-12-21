"""Exact 15 structured SSE event types emitted by Genie Agent."""

from __future__ import annotations

from typing import Any

ALL_SSE_EVENT_TYPES = frozenset(
    {
        "conversation.created",
        "message.started",
        "message.delta",
        "agent.status",
        "tool.started",
        "tool.completed",
        "tool.failed",
        "clarification.required",
        "order.preview",
        "approval.required",
        "order.confirmation.required",
        "order.placed",
        "order.cancelled",
        "error",
        "message.completed",
    }
)


def make_sse_event(event_type: str, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    if event_type not in ALL_SSE_EVENT_TYPES:
        raise ValueError(f"Unknown SSE event type '{event_type}'.")
    return event_type, data
