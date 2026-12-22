"""Metric 3: Real MCP tool-call accounting (separating MCP tools vs non-tool actions)."""

from __future__ import annotations

from collections import Counter
from typing import Any

REQUIRED_MCP_TOOLS = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
)
READ_ONLY_TOOLS = frozenset({"search_restaurants", "get_menu", "view_cart", "track_order"})
TRANSACTIONAL_TOOLS = frozenset({"add_to_cart", "preview_order", "place_order", "cancel_order"})
NON_TOOL_MCP_ACTIONS = frozenset(
    {"approve_budget_override", "approve_high_value", "update_cart_item", "remove_cart_item", "clear_cart"}
)


def summarize_tool_calls(per_intent_events: list[list[dict[str, Any]]]) -> dict[str, Any]:
    total_intents = len(per_intent_events)
    dist: Counter[str] = Counter()
    non_tool_dist: Counter[str] = Counter()
    total_mcp_calls = 0
    total_failures = 0
    total_blocked = 0
    read_only = 0
    transactional = 0
    per_intent_counts: list[int] = []

    for events in per_intent_events:
        intent_mcp_count = 0
        for ev in events:
            name = str(ev.get("tool_name", ""))
            status = str(ev.get("execution_status", ""))
            if name in NON_TOOL_MCP_ACTIONS:
                non_tool_dist[name] += 1
                continue
            if name not in REQUIRED_MCP_TOOLS:
                continue
            # Count actually executed MCP calls (exclude merely blocked LLM requests)
            if status == "blocked":
                total_blocked += 1
                continue
            intent_mcp_count += 1
            total_mcp_calls += 1
            dist[name] += 1
            if status == "failed":
                total_failures += 1
            if name in READ_ONLY_TOOLS:
                read_only += 1
            elif name in TRANSACTIONAL_TOOLS:
                transactional += 1
        per_intent_counts.append(intent_mcp_count)

    avg = round(total_mcp_calls / total_intents, 3) if total_intents > 0 else 0.0
    return {
        "total_executed_mcp_calls": total_mcp_calls,
        "average_mcp_calls_per_intent": avg,
        "read_only_calls": read_only,
        "transactional_calls": transactional,
        "tool_failure_count": total_failures,
        "blocked_llm_attempts": total_blocked,
        "tool_distribution": dict(sorted(dist.items())),
        "non_tool_action_distribution": dict(sorted(non_tool_dist.items())),
        "calls_per_intent": per_intent_counts,
    }
