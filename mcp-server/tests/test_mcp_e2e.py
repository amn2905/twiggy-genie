"""End-to-end Streamable HTTP MCP tests against live Commerce API + isolated twiggy_genie_test.

Run when E2E_MCP_URL and E2E_COMMERCE_API_URL point at isolated test instances:
    pytest tests/test_mcp_e2e.py
"""

from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MCP_URL = os.getenv("E2E_MCP_URL")
API_URL = os.getenv("E2E_COMMERCE_API_URL")
INTERNAL_SECRET = os.getenv("INTERNAL_SERVICE_SECRET", "")

pytestmark = pytest.mark.skipif(
    not (MCP_URL and API_URL),
    reason="E2E_MCP_URL and E2E_COMMERCE_API_URL not set (run via isolated Docker test stack).",
)

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@asynccontextmanager
async def mcp_session(token: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(headers=headers, timeout=20.0) as http_client:
        async with streamable_http_client(MCP_URL, http_client=http_client) as (read, write, _get_sid):
            async with ClientSession(read, write) as session:
                init_res = await session.initialize()
                yield session, init_res


def _parse_tool_result(result) -> tuple[bool, dict]:
    text = ""
    if result.content:
        text = getattr(result.content[0], "text", "") or ""
    if not text:
        return bool(result.isError), {}
    # FastMCP wraps raised ToolError as: "Error executing tool <name>: {json}"
    if result.isError and "{" in text and not text.lstrip().startswith("{"):
        text = text[text.find("{") :]
    payload = json.loads(text)
    return bool(result.isError), payload


async def _create_eval_token(diet: str, allergens: list[str], city: str, budget: int | None) -> str:
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{API_URL}/api/eval/token",
            json={"diet": diet, "allergens": allergens, "city": city, "budget": budget},
        )
        assert res.status_code == 201, res.text
        return res.json()["token"]


async def _register_user_and_issue_mcp_token(diet: str, allergens: list[str], budget: int | None) -> tuple[str, str, str]:
    email = f"mcptest-{uuid.uuid4().hex[:10]}@example.com"
    async with httpx.AsyncClient(timeout=15.0) as client:
        reg = await client.post(
            f"{API_URL}/api/auth/register",
            json={
                "name": "MCP E2E User",
                "email": email,
                "password": "StrongPassword!123",
                "city": "Bengaluru",
                "delivery_address": "10 MG Road, Bengaluru",
                "diet": diet,
                "allergens": allergens,
                "default_budget": budget,
            },
        )
        assert reg.status_code == 201, reg.text
        jwt_token = reg.json()["access_token"]
        tok = await client.post(
            f"{API_URL}/api/auth/mcp-tokens",
            headers={"Authorization": f"Bearer {jwt_token}"},
            json={"label": "E2E Inspector", "expires_in_days": 1},
        )
        assert tok.status_code == 201, tok.text
        return jwt_token, tok.json()["token"], tok.json()["metadata"]["id"]


@pytest.mark.asyncio
async def test_health_ready_and_auth_rejections() -> None:
    base_mcp = MCP_URL.rsplit("/mcp", 1)[0]
    async with httpx.AsyncClient(timeout=10.0) as client:
        h = await client.get(f"{base_mcp}/health")
        assert h.status_code == 200
        assert h.json()["endpoint"] == "/mcp"

        r = await client.get(f"{base_mcp}/ready")
        assert r.status_code == 200
        assert r.json()["commerce_api_reachable"] is True

        # Missing Authorization header.
        no_auth = await client.post(
            MCP_URL,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert no_auth.status_code == 401
        assert no_auth.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

        # Invalid token.
        bad_auth = await client.post(
            MCP_URL,
            headers={"Authorization": "Bearer tg_mcp_invalid_token_value"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert bad_auth.status_code == 401
        assert bad_auth.json()["error"]["code"] == "INVALID_TOKEN"

        # Wrong auth scheme.
        bad_scheme = await client.post(
            MCP_URL,
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert bad_scheme.status_code == 401
        assert bad_scheme.json()["error"]["code"] == "INVALID_TOKEN"

        # Revoked token rejected immediately.
        jwt_tok, raw_tok, tok_id = await _register_user_and_issue_mcp_token("veg", [], 1000)
        rev = await client.delete(
            f"{API_URL}/api/auth/mcp-tokens/{tok_id}",
            headers={"Authorization": f"Bearer {jwt_tok}"},
        )
        assert rev.status_code == 200

        rev_req = await client.post(
            MCP_URL,
            headers={"Authorization": f"Bearer {raw_tok}"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert rev_req.status_code == 401
        assert rev_req.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_initialize_discovery_and_full_order_lifecycle() -> None:
    token_a = await _create_eval_token("veg", ["peanut"], "Bengaluru", 1000)
    token_b = await _create_eval_token("veg", [], "Bengaluru", 1000)

    async with mcp_session(token_a) as (session, init_res):
        assert init_res.serverInfo.name == "Twiggy MCP Server"
        tools_res = await session.list_tools()
        assert {t.name for t in tools_res.tools} == EXPECTED_TOOLS
        assert len(tools_res.tools) == 8

        # 1. search_restaurants (open only by default, respects veg profile)
        is_err, search_out = _parse_tool_result(
            await session.call_tool("search_restaurants", {"city": "Bengaluru", "limit": 20})
        )
        assert not is_err
        assert search_out["total_matches"] > 0
        assert all(r["is_open"] is True for r in search_out["restaurants"])
        assert all(r["id"] != "R013" for r in search_out["restaurants"])  # closed in dataset

        # 2. get_menu on R001 with peanut exclusion
        is_err, menu_out = _parse_tool_result(
            await session.call_tool(
                "get_menu",
                {"restaurant_id": "R001", "exclude_allergens": ["peanut"]},
            )
        )
        assert not is_err
        assert menu_out["total_dishes"] >= 1
        assert all(d["allergens"] is not None and "peanut" not in d["allergens"] for d in menu_out["dishes"])

        # Pick a safe veg peanut-free dish from R001 (e.g. D0001 Mysore Masala Dosa)
        safe_dish = next(d for d in menu_out["dishes"] if d["veg_type"] == "veg" and d["price_inr"] <= 400)

        # 3. add_to_cart guardrail: reject nonveg dish (D0002 Chettinad Chicken in R001)
        is_err, nonveg_err = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
        )
        assert is_err
        assert nonveg_err["error"]["code"] == "DIETARY_RESTRICTION"

        # Closed restaurant dish (R013) rejected
        is_err, closed_menu = _parse_tool_result(
            await session.call_tool("get_menu", {"restaurant_id": "R013"})
        )
        assert not is_err
        closed_dish_id = closed_menu["dishes"][0]["id"]
        is_err, closed_err = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": closed_dish_id, "quantity": 1})
        )
        assert is_err
        assert closed_err["error"]["code"] == "RESTAURANT_CLOSED"

        # Add safe dish
        is_err, added_cart = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": safe_dish["id"], "quantity": 1})
        )
        assert not is_err
        assert added_cart["subtotal_inr"] == safe_dish["price_inr"]

        # Mixed-restaurant cart conflict (pick a veg dish from R002)
        is_err, r2_menu = _parse_tool_result(
            await session.call_tool("get_menu", {"restaurant_id": "R002", "diet": "veg", "exclude_allergens": ["peanut"]})
        )
        assert not is_err
        is_err, mixed_err = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": r2_menu["dishes"][0]["id"], "quantity": 1})
        )
        assert is_err
        assert mixed_err["error"]["code"] == "CART_RESTAURANT_CONFLICT"

        # 4. view_cart
        is_err, cart_out = _parse_tool_result(await session.call_tool("view_cart", {}))
        assert not is_err
        assert cart_out["final_total_inr"] == cart_out["subtotal_inr"] + cart_out["delivery_fee_inr"] + cart_out["service_fee_inr"]

        # 5. preview_order
        is_err, preview_out = _parse_tool_result(await session.call_tool("preview_order", {}))
        assert not is_err
        conf_id = preview_out["confirmation_id"]
        assert conf_id.startswith("tg_conf_")

        # Missing/blank confirmation rejected
        is_err, blank_err = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": "   "}))
        assert is_err
        assert blank_err["error"]["code"] == "CONFIRMATION_REQUIRED"

        # Cross-user confirmation hijack & cart isolation
        async with mcp_session(token_b) as (session_b, _):
            is_err, cart_b = _parse_tool_result(await session_b.call_tool("view_cart", {}))
            assert not is_err
            assert cart_b["items"] == []

            is_err, hijack_err = _parse_tool_result(
                await session_b.call_tool("place_order", {"confirmation_id": conf_id})
            )
            assert is_err
            assert hijack_err["error"]["code"] == "CONFIRMATION_NOT_FOUND"

        # 6. place_order succeeds once
        is_err, order_out = _parse_tool_result(
            await session.call_tool("place_order", {"confirmation_id": conf_id})
        )
        assert not is_err
        order_id = order_out["order_id"]
        assert order_out["status"] == "PLACED"

        # Replay fails
        is_err, replay_err = _parse_tool_result(
            await session.call_tool("place_order", {"confirmation_id": conf_id})
        )
        assert is_err
        assert replay_err["error"]["code"] == "CONFIRMATION_ALREADY_USED"

        # 7. track_order own succeeds; other user rejected
        is_err, track_out = _parse_tool_result(
            await session.call_tool("track_order", {"order_id": order_id})
        )
        assert not is_err
        assert track_out["current_status"] == "PLACED"
        assert len(track_out["status_history"]) == 1

        async with mcp_session(token_b) as (session_b, _):
            is_err, other_track = _parse_tool_result(
                await session_b.call_tool("track_order", {"order_id": order_id})
            )
            assert is_err
            assert other_track["error"]["code"] == "ORDER_NOT_FOUND"

        # 8. cancel_order eligible succeeds; double cancel fails
        is_err, cancel_out = _parse_tool_result(
            await session.call_tool("cancel_order", {"order_id": order_id, "reason": "MCP E2E test"})
        )
        assert not is_err
        assert cancel_out["status"] == "CANCELLED"

        is_err, cancel_again = _parse_tool_result(
            await session.call_tool("cancel_order", {"order_id": order_id})
        )
        assert is_err
        assert cancel_again["error"]["code"] == "ORDER_ALREADY_CANCELLED"


@pytest.mark.asyncio
async def test_guardrails_jain_peanut_unknown_allergen_and_dual_approvals() -> None:
    # 1. Jain user cannot add non-Jain dish D0001 (Mysore Masala Dosa has jain_friendly=False)
    jain_token = await _create_eval_token("jain", [], "Bengaluru", 1000)
    async with mcp_session(jain_token) as (session, _):
        is_err, jain_err = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
        )
        assert is_err
        assert jain_err["error"]["code"] == "DIETARY_RESTRICTION"

    # 2. Peanut-allergic user cannot add a peanut dish from R001
    peanut_token = await _create_eval_token("nonveg", ["peanut"], "Bengaluru", 1000)
    async with mcp_session(peanut_token) as (session, _):
        is_err, menu_all = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
        assert not is_err
        peanut_dish = next(d for d in menu_all["dishes"] if d["allergens"] and "peanut" in d["allergens"])
        is_err, peanut_err = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": peanut_dish["id"], "quantity": 1})
        )
        assert is_err
        assert peanut_err["error"]["code"] == "ALLERGEN_VIOLATION"

    # 3. Dual approval enforcement (saved budget=400 AND total > ₹2,000)
    bulk_token = await _create_eval_token("veg", [], "Bengaluru", 400)
    async with mcp_session(bulk_token) as (session, _):
        # D0001 is ₹343 -> 7 * 343 = 2401 + 35 = 2436 (> 400 AND > 2000!)
        is_err, _ = _parse_tool_result(
            await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
        )
        assert not is_err
        is_err, preview = _parse_tool_result(await session.call_tool("preview_order", {}))
        assert not is_err
        assert preview["requires_budget_override"] is True
        assert preview["requires_high_value_confirm"] is True
        conf_id = preview["confirmation_id"]

        # Place blocked without budget approval
        is_err, b_err = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": conf_id}))
        assert is_err
        assert b_err["error"]["code"] == "BUDGET_APPROVAL_REQUIRED"

        # Approve budget override via Commerce API -> STILL blocked for high-value
        async with httpx.AsyncClient(timeout=15.0) as client:
            r_b = await client.post(
                f"{API_URL}/api/checkout/confirmations/{conf_id}/approve-budget-override",
                headers={"Authorization": f"Bearer {bulk_token}"},
            )
            assert r_b.status_code == 200

        is_err, hv_err = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": conf_id}))
        assert is_err
        assert hv_err["error"]["code"] == "HIGH_VALUE_APPROVAL_REQUIRED"

        # Approve independent high-value -> NOW place_order succeeds!
        async with httpx.AsyncClient(timeout=15.0) as client:
            r_hv = await client.post(
                f"{API_URL}/api/checkout/confirmations/{conf_id}/approve-high-value",
                headers={"Authorization": f"Bearer {bulk_token}"},
            )
            assert r_hv.status_code == 200

        is_err, placed = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": conf_id}))
        assert not is_err
        assert placed["budget_override_used"] is True
        assert placed["high_value_confirmed"] is True

        # Wait — also test cart modification invalidates confirmation
        is_err, _ = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
        assert not is_err
        is_err, p2 = _parse_tool_result(await session.call_tool("preview_order", {}))
        assert not is_err
        c2 = p2["confirmation_id"]
        is_err, _ = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
        assert not is_err
        is_err, inv_err = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": c2}))
        assert is_err
        assert inv_err["error"]["code"] == "CONFIRMATION_INVALIDATED"


@pytest.mark.asyncio
async def test_get_menu_preserves_unknown_metadata_and_blocks_unsafe_order() -> None:
    """When seeded test DB has NULL allergen / unavailable dish rows (injected via E2E runner), verify MCP handles them conservatively."""
    unknown_dish_id = os.getenv("E2E_UNKNOWN_ALLERGEN_DISH_ID")
    unavail_dish_id = os.getenv("E2E_UNAVAILABLE_DISH_ID")
    expired_token = os.getenv("E2E_EXPIRED_TOKEN")
    expired_conf_id = os.getenv("E2E_EXPIRED_CONF_ID")
    expired_conf_token = os.getenv("E2E_EXPIRED_CONF_TOKEN")
    non_cancellable_order_id = os.getenv("E2E_NON_CANCELLABLE_ORDER_ID")
    non_cancellable_token = os.getenv("E2E_NON_CANCELLABLE_TOKEN")

    if expired_token:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(
                MCP_URL,
                headers={"Authorization": f"Bearer {expired_token}"},
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            assert res.status_code == 401
            assert res.json()["error"]["code"] == "TOKEN_EXPIRED"

    if unknown_dish_id:
        tok = await _create_eval_token("veg", ["peanut"], "Bengaluru", 1000)
        async with mcp_session(tok) as (session, _):
            is_err, menu = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
            assert not is_err
            target = next(d for d in menu["dishes"] if d["id"] == unknown_dish_id)
            assert target["allergens"] is None
            assert target["is_allergen_data_known"] is False

            is_err, unk_err = _parse_tool_result(
                await session.call_tool("add_to_cart", {"dish_id": unknown_dish_id, "quantity": 1})
            )
            assert is_err
            assert unk_err["error"]["code"] == "ALLERGEN_DATA_UNKNOWN"

    if unavail_dish_id:
        tok = await _create_eval_token("veg", [], "Bengaluru", 1000)
        async with mcp_session(tok) as (session, _):
            is_err, unav_err = _parse_tool_result(
                await session.call_tool("add_to_cart", {"dish_id": unavail_dish_id, "quantity": 1})
            )
            assert is_err
            assert unav_err["error"]["code"] == "DISH_UNAVAILABLE"

    if expired_conf_id and expired_conf_token:
        async with mcp_session(expired_conf_token) as (session, _):
            is_err, exp_err = _parse_tool_result(
                await session.call_tool("place_order", {"confirmation_id": expired_conf_id})
            )
            assert is_err
            assert exp_err["error"]["code"] == "CONFIRMATION_EXPIRED"

    if non_cancellable_order_id and non_cancellable_token:
        async with mcp_session(non_cancellable_token) as (session, _):
            is_err, nc_err = _parse_tool_result(
                await session.call_tool("cancel_order", {"order_id": non_cancellable_order_id})
            )
            assert is_err
            assert nc_err["error"]["code"] == "ORDER_CANNOT_BE_CANCELLED"


@pytest.mark.asyncio
async def test_mcp_layer_approvals_and_cart_actions_endpoints() -> None:
    """Verify authenticated non-tool /mcp/approvals/* and /mcp/cart-actions/* endpoints."""
    base_mcp = MCP_URL.rsplit("/mcp", 1)[0]
    token_a = await _create_eval_token("veg", [], "Bengaluru", 400)
    token_b = await _create_eval_token("veg", [], "Bengaluru", 400)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    async with httpx.AsyncClient(timeout=15.0) as client:
        # Unauthenticated calls must be rejected with 401.
        assert (await client.post(f"{base_mcp}/mcp/approvals/budget-override", json={"confirmation_id": "x"})).status_code == 401
        assert (await client.post(f"{base_mcp}/mcp/approvals/high-value", json={"confirmation_id": "x"})).status_code == 401
        assert (await client.patch(f"{base_mcp}/mcp/cart-actions/items/fake", json={"quantity": 2})).status_code == 401
        assert (await client.delete(f"{base_mcp}/mcp/cart-actions/items/fake")).status_code == 401
        assert (await client.delete(f"{base_mcp}/mcp/cart-actions")).status_code == 401

        # Add D0001 (₹343), update qty to 7 via /mcp/cart-actions/items/{id} -> > ₹400 AND > ₹2,000.
        async with mcp_session(token_a) as (session, _):
            # tools/list remains strictly 8 tools.
            tools_res = await session.list_tools()
            assert {t.name for t in tools_res.tools} == EXPECTED_TOOLS
            assert len(tools_res.tools) == 8

            is_err, cart = _parse_tool_result(
                await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            )
            assert not is_err
            item_id = cart["items"][0]["cart_item_id"]

            # Cross-user cart mutation blocked.
            cross = await client.patch(
                f"{base_mcp}/mcp/cart-actions/items/{item_id}",
                headers=headers_b,
                json={"quantity": 2},
            )
            assert cross.status_code == 404

            # Invalid quantity rejected.
            bad_qty = await client.patch(
                f"{base_mcp}/mcp/cart-actions/items/{item_id}",
                headers=headers_a,
                json={"quantity": 0},
            )
            assert bad_qty.status_code == 422

            # Valid update to 7 via MCP cart action.
            upd = await client.patch(
                f"{base_mcp}/mcp/cart-actions/items/{item_id}",
                headers=headers_a,
                json={"quantity": 7},
            )
            assert upd.status_code == 200
            assert upd.json()["items"][0]["quantity"] == 7

            # Preview requires both approvals.
            is_err, prev = _parse_tool_result(await session.call_tool("preview_order", {}))
            assert not is_err
            conf_id = prev["confirmation_id"]
            assert prev["requires_budget_override"] is True
            assert prev["requires_high_value_confirm"] is True

            # Cross-user approval rejected.
            cross_app = await client.post(
                f"{base_mcp}/mcp/approvals/budget-override",
                headers=headers_b,
                json={"confirmation_id": conf_id},
            )
            assert cross_app.status_code == 404

            # Approve budget override via MCP layer -> still requires high-value.
            ab = await client.post(
                f"{base_mcp}/mcp/approvals/budget-override",
                headers=headers_a,
                json={"confirmation_id": conf_id},
            )
            assert ab.status_code == 200
            assert ab.json()["budget_override_approved"] is True
            assert ab.json()["ready_to_place"] is False

            # Approve high-value via MCP layer -> ready to place.
            ahv = await client.post(
                f"{base_mcp}/mcp/approvals/high-value",
                headers=headers_a,
                json={"confirmation_id": conf_id},
            )
            assert ahv.status_code == 200
            assert ahv.json()["high_value_approved"] is True
            assert ahv.json()["ready_to_place"] is True

            # Remove item & clear cart via MCP cart actions.
            rm = await client.delete(
                f"{base_mcp}/mcp/cart-actions/items/{item_id}",
                headers=headers_a,
            )
            assert rm.status_code == 200
            assert rm.json()["items"] == []

            clr = await client.delete(f"{base_mcp}/mcp/cart-actions", headers=headers_a)
            assert clr.status_code == 200
