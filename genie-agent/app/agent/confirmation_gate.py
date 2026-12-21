"""Deterministic backend confirmation and approval gate.

NEVER trusts the LLM to decide whether the user approved a budget override,
high-value order (> INR 2,000), or final order placement.
"""

from __future__ import annotations

import re
from enum import StrEnum


class GateDecision(StrEnum):
    APPROVE = "APPROVE"
    DECLINE = "DECLINE"
    AMBIGUOUS = "AMBIGUOUS"


_HEDGE_RE = re.compile(r"\b(maybe|perhaps|not sure|guess|probably|later|wait|hmm+|if|what about|change|modify|add|remove|replace|\?)\b")

_APPROVE_BUDGET_RE = re.compile(
    r"^(?:yes,?\s*)?(?:approve(?:\s+(?:the\s+)?budget(?:\s+override)?)?|ok(?:ay)?,?\s*approve|yes|go\s+ahead(?:\s+with\s+(?:the\s+)?budget\s+override)?|proceed|i\s+approve)[.!\s]*$"
)
_APPROVE_HIGH_VALUE_RE = re.compile(
    r"^(?:yes,?\s*)?(?:approve(?:\s+(?:the\s+)?high[- ]value(?:\s+order)?)?|confirm\s+high[- ]value|yes|proceed|i\s+approve|go\s+ahead)[.!\s]*$"
)
_CONFIRM_ORDER_RE = re.compile(
    r"^(?:yes,?\s*)?(?:confirm(?:\s+(?:and\s+)?place(?:\s+(?:my|the)\s+order)?)?|yes\s+place\s+(?:my|the)\s+order|place\s+(?:my|the)\s+order|yes,?\s*confirm|go\s+ahead(?:\s+and\s+place\s+it)?|yes)[.!\s]*$"
)
_DECLINE_RE = re.compile(
    r"^(?:no|nope|nah|cancel|reject|stop|don't|do not|never\s*mind|abort|skip)(?:\s+(?:it|this|the\s+order|approval))?[.!\s]*$"
)


def classify_gate_reply(message: str, *, state: str) -> GateDecision:
    """Classify a user's reply strictly against the single active gate state."""
    cleaned = message.strip().lower()
    if not cleaned:
        return GateDecision.AMBIGUOUS

    if _DECLINE_RE.match(cleaned):
        return GateDecision.DECLINE

    # Reject hedged replies, questions, or cart-modification instructions at approval gates.
    if _HEDGE_RE.search(cleaned):
        return GateDecision.AMBIGUOUS

    if state == "AWAITING_BUDGET_APPROVAL" and _APPROVE_BUDGET_RE.match(cleaned):
        return GateDecision.APPROVE
    if state == "AWAITING_HIGH_VALUE_APPROVAL" and _APPROVE_HIGH_VALUE_RE.match(cleaned):
        return GateDecision.APPROVE
    if state == "AWAITING_ORDER_CONFIRMATION" and _CONFIRM_ORDER_RE.match(cleaned):
        return GateDecision.APPROVE

    return GateDecision.AMBIGUOUS


def is_bare_affirmative(message: str) -> bool:
    """Detect bare 'yes'/'confirm'/'place my order' when no pending preview exists."""
    cleaned = message.strip().lower()
    return bool(_CONFIRM_ORDER_RE.match(cleaned))
