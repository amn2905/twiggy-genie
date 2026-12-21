"""Deterministic order-confirmation state machine constants and transitions."""

from __future__ import annotations

from enum import StrEnum


class ConversationState(StrEnum):
    IDLE = "IDLE"
    AWAITING_CLARIFICATION = "AWAITING_CLARIFICATION"
    AWAITING_BUDGET_APPROVAL = "AWAITING_BUDGET_APPROVAL"
    AWAITING_HIGH_VALUE_APPROVAL = "AWAITING_HIGH_VALUE_APPROVAL"
    AWAITING_ORDER_CONFIRMATION = "AWAITING_ORDER_CONFIRMATION"
    ORDER_PLACED = "ORDER_PLACED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    ORDER_FAILED = "ORDER_FAILED"


PENDING_STATES = frozenset(
    {
        ConversationState.AWAITING_BUDGET_APPROVAL,
        ConversationState.AWAITING_HIGH_VALUE_APPROVAL,
        ConversationState.AWAITING_ORDER_CONFIRMATION,
    }
)


def initial_preview_state(
    *, requires_budget_override: bool, requires_high_value_confirm: bool
) -> ConversationState:
    """Compute next deterministic state after a valid order preview."""
    if requires_budget_override:
        return ConversationState.AWAITING_BUDGET_APPROVAL
    if requires_high_value_confirm:
        return ConversationState.AWAITING_HIGH_VALUE_APPROVAL
    return ConversationState.AWAITING_ORDER_CONFIRMATION


def next_state_after_budget_approval(*, requires_high_value_confirm: bool, high_value_approved: bool) -> ConversationState:
    """Never place the order directly on budget approval; advance to next required gate."""
    if requires_high_value_confirm and not high_value_approved:
        return ConversationState.AWAITING_HIGH_VALUE_APPROVAL
    return ConversationState.AWAITING_ORDER_CONFIRMATION
