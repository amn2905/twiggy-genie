"""Safe MCP tool execution with timeouts, read-only retries, and secret sanitization."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from app.mcp.client import McpClientError, McpToolResult, TwiggyMcpClient
from app.observability.logging import scrub_text

# Strictly read-only tools may retry once on transient transport failure.
# Transactional tools (add_to_cart, preview_order, place_order, cancel_order) NEVER auto-retry!
READ_ONLY_TOOLS = frozenset({"search_restaurants", "get_menu", "view_cart", "track_order"})


def sanitize_args_summary(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in args.items():
        if k.lower() in {"confirmation_id", "token", "authorization", "password", "secret"}:
            out[k] = "[REDACTED]"
        elif isinstance(v, str):
            out[k] = scrub_text(v)[:120]
        else:
            out[k] = v
    return out


def summarize_tool_output(tool_name: str, result: McpToolResult) -> tuple[str, dict[str, Any]]:
    if result.is_error:
        err = result.payload.get("error", {})
        code = str(err.get("code", "TOOL_ERROR"))
        msg = scrub_text(str(err.get("message", "Tool execution failed.")))
        return msg, {"error_code": code, "message": msg}

    p = result.payload
    if tool_name == "search_restaurants":
        count = int(p.get("total_matches", len(p.get("restaurants", []))))
        return f"Found {count} matching restaurant(s).", {"total_matches": count}
    if tool_name == "get_menu":
        count = int(p.get("total_dishes", len(p.get("dishes", []))))
        rname = (p.get("restaurant") or {}).get("name", "")
        return f"Retrieved {count} dish(es) from {rname}.", {"total_dishes": count, "restaurant": rname}
    if tool_name in {"add_to_cart", "view_cart"}:
        items = p.get("items") or []
        total = p.get("final_total_inr", 0)
        return f"Cart has {len(items)} item line(s); total ₹{total}.", {"item_lines": len(items), "final_total_inr": total}
    if tool_name == "preview_order":
        total = p.get("final_total_inr", 0)
        return f"Prepared order preview for ₹{total}.", {
            "final_total_inr": total,
            "requires_budget_override": bool(p.get("requires_budget_override")),
            "requires_high_value_confirm": bool(p.get("requires_high_value_confirm")),
        }
    if tool_name == "place_order":
        return f"Order {p.get('order_number', '')} placed ({p.get('status', 'PLACED')}).", {
            "order_number": p.get("order_number"),
            "status": p.get("status"),
            "total_payable_inr": p.get("total_payable_inr"),
        }
    if tool_name == "track_order":
        return f"Order {p.get('order_number', '')} is {p.get('current_status', '')}.", {
            "order_number": p.get("order_number"),
            "current_status": p.get("current_status"),
        }
    if tool_name == "cancel_order":
        return f"Order {p.get('order_number', '')} cancelled.", {
            "order_number": p.get("order_number"),
            "status": p.get("status"),
        }
    return "Completed.", {"ok": True}


async def execute_mcp_tool(
    client: TwiggyMcpClient,
    *,
    tool_name: str,
    arguments: dict[str, Any],
    timeout_seconds: float = 15.0,
) -> tuple[McpToolResult, int]:
    """Execute one actual MCP tool with timeout and read-only transient retry."""
    attempts = 2 if tool_name in READ_ONLY_TOOLS else 1
    started = time.perf_counter()
    last_exc: Exception | None = None

    for attempt in range(attempts):
        try:
            result = await asyncio.wait_for(
                client.call_tool(tool_name, arguments), timeout=timeout_seconds
            )
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return result, elapsed_ms
        except asyncio.TimeoutError as exc:
            last_exc = McpClientError(
                "TOOL_TIMEOUT",
                f"Tool '{tool_name}' timed out after {timeout_seconds}s.",
                uncertain=(tool_name == "place_order"),
            )
            if attempt + 1 >= attempts:
                raise last_exc from exc
        except McpClientError as exc:
            last_exc = exc
            if attempt + 1 >= attempts or exc.uncertain:
                raise
    assert last_exc is not None
    raise last_exc
