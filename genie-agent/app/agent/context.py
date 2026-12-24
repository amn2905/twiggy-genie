"""Compact conversation context memory for resolving natural references across turns."""

from __future__ import annotations

from typing import Any


def update_context_from_tool_result(
    existing: dict[str, Any] | None, tool_name: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """Capture concise entity references ('the second one', 'that dosa', 'previous item')."""
    ctx = dict(existing or {})
    if "error" in payload:
        return ctx

    if tool_name == "search_restaurants" and isinstance(payload.get("restaurants"), list):
        ctx["last_restaurants"] = [
            {
                "index": idx,
                "id": str(r.get("id", "")),
                "name": str(r.get("name", "")),
                "cuisine": str(r.get("cuisine", "")),
            }
            for idx, r in enumerate(payload["restaurants"][:10], start=1)
            if isinstance(r, dict) and r.get("id")
        ]
    elif tool_name == "get_menu" and isinstance(payload.get("dishes"), list):
        rest = payload.get("restaurant") or {}
        ctx["last_menu"] = {
            "restaurant_id": str(rest.get("id", "")),
            "restaurant_name": str(rest.get("name", "")),
            "dishes": [
                {
                    "index": idx,
                    "id": str(d.get("id", "")),
                    "name": str(d.get("name", "")),
                    "price_inr": d.get("price_inr"),
                    "spice_level": d.get("spice_level"),
                }
                for idx, d in enumerate(payload["dishes"][:25], start=1)
                if isinstance(d, dict) and d.get("id")
            ],
        }
    elif tool_name in {"add_to_cart", "view_cart"} and isinstance(payload.get("items"), list):
        items = payload["items"]
        if items:
            last = items[-1]
            ctx["last_cart_items"] = [
                {
                    "cart_item_id": str(it.get("cart_item_id", "")),
                    "dish_id": str(it.get("dish_id", "")),
                    "dish_name": str(it.get("dish_name", "")),
                    "quantity": int(it.get("quantity", 1)),
                }
                for it in items[-8:]
                if isinstance(it, dict)
            ]
            ctx["last_added_dish"] = {
                "dish_id": str(last.get("dish_id", "")),
                "dish_name": str(last.get("dish_name", "")),
            }
        else:
            ctx["last_cart_items"] = []
            ctx.pop("last_added_dish", None)
    elif tool_name == "place_order" and payload.get("order_id"):
        ctx["last_order_id"] = str(payload["order_id"])
        if payload.get("order_number"):
            ctx["last_order_number"] = str(payload["order_number"])
    return ctx


def format_context_for_prompt(context_json: dict[str, Any] | None) -> str:
    """Render concise reference state without bloating LLM input tokens."""
    if not context_json:
        return "none"
    parts: list[str] = []
    rests = context_json.get("last_restaurants")
    if isinstance(rests, list) and rests:
        listed = ", ".join(f"#{r.get('index')}:{r.get('id')} {r.get('name')}" for r in rests[:6])
        parts.append(f"last_restaurants=[{listed}]")
    menu = context_json.get("last_menu")
    if isinstance(menu, dict) and menu.get("restaurant_id"):
        parts.append(
            f"last_menu={menu.get('restaurant_id')} ({menu.get('restaurant_name','')}, "
            f"{len(menu.get('dishes') or [])} dishes shown)"
        )
    cart = context_json.get("last_cart_items")
    if isinstance(cart, list) and cart:
        c_str = ", ".join(f"{it.get('quantity')}x {it.get('dish_name')}({it.get('dish_id')})" for it in cart)
        parts.append(f"cart=[{c_str}]")
    last_oid = context_json.get("last_order_id")
    if last_oid:
        parts.append(f"last_order_id={last_oid}")
    return " | ".join(parts) if parts else "none"
