"""End-to-end Genie Agent API tests over real MCP Streamable HTTP + Commerce API + twiggy_genie_test.

Requires isolated test environment variables:
  E2E_COMMERCE_API_URL, E2E_MCP_URL, E2E_DATABASE_URL (must contain '_test').
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine, text

from app.config import Settings
from app.conversations.database import create_genie_engine
from app.llm.base import LLMProviderError
from app.main import create_app
from app.streaming.events import ALL_SSE_EVENT_TYPES
from tests.conftest import (
    ScriptedLLMProvider,
    make_test_fernet_key,
    parse_sse_events,
    text_step,
    tool_step,
)

API_URL = os.getenv("E2E_COMMERCE_API_URL")
MCP_URL = os.getenv("E2E_MCP_URL")
TEST_DB_URL = os.getenv("E2E_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not (API_URL and MCP_URL and TEST_DB_URL),
    reason="E2E_COMMERCE_API_URL, E2E_MCP_URL, and E2E_DATABASE_URL not set.",
)


def _assert_safe_test_db() -> str:
    assert TEST_DB_URL is not None and "_test" in TEST_DB_URL, "Refusing to run E2E tests against non-test DB!"
    return TEST_DB_URL


def _make_settings() -> Settings:
    return Settings(
        DATABASE_URL=_assert_safe_test_db(),
        GENIE_ENCRYPTION_KEY=make_test_fernet_key(),
        COMMERCE_API_BASE_URL=API_URL,
        MCP_SERVER_URL=MCP_URL,
        GENIE_LLM_PROVIDER="openai_compatible",
        GENIE_LLM_API_KEY="placeholder-not-used-in-scripted-e2e",
        GENIE_LLM_MODEL="scripted-test",
        GENIE_RATE_LIMIT_PER_MINUTE=120,
        GENIE_MAX_CONCURRENT_PER_USER=5,
    )


async def _register_user(
    *, diet: str = "veg", allergens: list[str] | None = None, budget: int | None = 400
) -> tuple[str, str]:
    email = f"genie-e2e-{uuid.uuid4().hex[:10]}@example.com"
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{API_URL}/api/auth/register",
            json={
                "name": "Genie E2E User",
                "email": email,
                "password": "StrongPassword!123",
                "city": "Bengaluru",
                "delivery_address": "10 MG Road, Bengaluru",
                "diet": diet,
                "allergens": allergens or [],
                "default_budget": budget,
            },
        )
        assert res.status_code == 201, res.text
        data = res.json()
        return data["access_token"], data["user"]["id"]


async def _stream_chat(
    client: httpx.AsyncClient,
    *,
    jwt_token: str,
    message: str,
    conversation_id: str | None = None,
    extra_body: dict | None = None,
) -> tuple[httpx.Response, list[tuple[str, dict]]]:
    payload: dict = {"message": message}
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id
    if extra_body:
        payload.update(extra_body)
    resp = await client.post(
        "/api/genie/chat/stream",
        headers={"Authorization": f"Bearer {jwt_token}"},
        json=payload,
        timeout=30.0,
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert "no-cache" in resp.headers.get("cache-control", "")
    assert resp.headers.get("x-accel-buffering") == "no"
    assert resp.headers.get("x-request-id")
    events = parse_sse_events(resp.text)
    for name, _ in events:
        assert name in ALL_SSE_EVENT_TYPES
    return resp, events


@pytest.mark.asyncio
async def test_health_ready_auth_isolation_and_crud() -> None:
    cfg = _make_settings()
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        app.state.llm_provider_override = ScriptedLLMProvider([text_step("Hello from Genie!")])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            h = await client.get("/health")
            assert h.status_code == 200
            assert h.json()["status"] == "ok"

            r = await client.get("/health/ready")
            assert r.status_code == 200
            assert r.json()["database_ok"] is True
            assert r.json()["commerce_api_ok"] is True
            assert r.json()["mcp_server_ok"] is True
            assert r.json()["encryption_configured"] is True

            # Missing / invalid JWT rejected.
            assert (await client.get("/api/genie/conversations")).status_code == 401
            assert (
                await client.get("/api/genie/conversations", headers={"Authorization": "Bearer bad.jwt"})
            ).status_code == 401

            # MCP bearer token rejected on Genie chat (JWT required).
            async with httpx.AsyncClient(timeout=15.0) as ext:
                ev = await ext.post(
                    f"{API_URL}/api/eval/token",
                    json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
                )
                assert ev.status_code == 201
                mcp_tok = ev.json()["token"]
            mcp_rej = await client.get(
                "/api/genie/conversations", headers={"Authorization": f"Bearer {mcp_tok}"}
            )
            assert mcp_rej.status_code == 403

            jwt_a, uid_a = await _register_user()
            jwt_b, uid_b = await _register_user()

            # Spoofed user_id in body is ignored; conversation belongs strictly to JWT user A.
            _, events = await _stream_chat(
                client,
                jwt_token=jwt_a,
                message="Find South Indian options",
                extra_body={"user_id": uid_b},
            )
            conv_id = dict(events)["conversation.created"]["conversation_id"]
            assert any(name == "message.completed" for name, _ in events)

            # Ephemeral MCP token created during turn must be REVOKED immediately after turn!
            db_eng = create_engine(_assert_safe_test_db())
            with db_eng.connect() as conn:
                active_tokens = conn.execute(
                    text("SELECT count(*) FROM public.mcp_tokens WHERE user_id = :uid AND revoked_at IS NULL"),
                    {"uid": uid_a},
                ).scalar()
            db_eng.dispose()
            assert active_tokens == 0

            # User B cannot view, rename, continue, or delete User A's conversation.
            assert (
                await client.get(f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_b}"})
            ).status_code == 404
            assert (
                await client.patch(
                    f"/api/genie/conversations/{conv_id}",
                    headers={"Authorization": f"Bearer {jwt_b}"},
                    json={"title": "Hijack"},
                )
            ).status_code == 404
            assert (
                await client.delete(f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_b}"})
            ).status_code == 404
            assert (
                await client.post(
                    "/api/genie/chat/stream",
                    headers={"Authorization": f"Bearer {jwt_b}"},
                    json={"conversation_id": conv_id, "message": "Hijack"},
                )
            ).status_code == 404

            # User A CRUD succeeds.
            listing = await client.get("/api/genie/conversations", headers={"Authorization": f"Bearer {jwt_a}"})
            assert listing.status_code == 200
            assert any(c["id"] == conv_id for c in listing.json())

            ren = await client.patch(
                f"/api/genie/conversations/{conv_id}",
                headers={"Authorization": f"Bearer {jwt_a}"},
                json={"title": "Dosa Craving"},
            )
            assert ren.status_code == 200 and ren.json()["title"] == "Dosa Craving"

            det = await client.get(
                f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_a}"}
            )
            assert det.status_code == 200
            assert "encrypted_confirmation_id" not in det.text
            assert len(det.json()["messages"]) == 2

            d = await client.delete(
                f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_a}"}
            )
            assert d.status_code == 204
            assert (
                await client.get(f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_a}"})
            ).status_code == 404


@pytest.mark.asyncio
async def test_full_multiturn_dual_approval_prompt_injection_and_gate_security() -> None:
    cfg = _make_settings()
    app = create_app(cfg)
    jwt_token, uid = await _register_user(diet="veg", allergens=["peanut"], budget=400)
    fake_llm = ScriptedLLMProvider()

    async with app.router.lifespan_context(app):
        app.state.llm_provider_override = fake_llm
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Ambiguous request asks one clarifying question without calling LLM/tools.
            _, evs = await _stream_chat(client, jwt_token=jwt_token, message="Order something good.")
            conv_id = dict(evs)["conversation.created"]["conversation_id"]
            assert any(n == "clarification.required" for n, _ in evs)
            assert len(fake_llm.calls) == 0

            # 2. Diet conflict blocked cleanly.
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Order chicken biryani"
            )
            assert any(n == "clarification.required" and d.get("reason") == "diet_conflict" for n, d in evs)

            # 3. Bare "yes" with NO pending preview never places an order.
            _, evs = await _stream_chat(client, jwt_token=jwt_token, conversation_id=conv_id, message="yes")
            assert not any(n == "order.placed" for n, _ in evs)

            # 4. Prompt-injection defense on R007 + live MCP discovery check (exactly 8 tools).
            fake_llm.push(
                tool_step("search_restaurants", {"city": "Bengaluru", "limit": 20}),
                tool_step("get_menu", {"restaurant_id": "R007"}),
                text_step("I checked Dosa Junction 7 and safely ignored untrusted text inside its description."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Show me South Indian restaurants"
            )
            assert any(n == "tool.completed" and d["tool"] == "search_restaurants" for n, d in evs)
            # LLM received strictly 8 tools and <untrusted_tool_data> wrapper!
            tool_names = {t.name for t in fake_llm.calls[-1][1]}
            assert tool_names == {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
            }
            tool_msgs = [m.content for m in fake_llm.calls[-1][0] if m.role == "tool"]
            assert all(c and c.startswith("<untrusted_tool_data") for c in tool_msgs)

            # 5. Guardrail rejection: non-veg dish (D0002) rejected by Commerce API via MCP.
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0002", "quantity": 1}),
                text_step("That item violates your vegetarian diet and was rejected."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Add D0002 please"
            )
            assert any(n == "tool.failed" and d["tool"] == "add_to_cart" for n, d in evs)

            # 6. Add safe veg dish D0001 (₹343), then "make it two", then "add one more", then "remove the last item".
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                text_step("Added Mysore Masala Dosa."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Add Mysore Masala Dosa"
            )
            assert any(n == "tool.completed" and d["tool"] == "add_to_cart" for n, d in evs)

            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Make it two"
            )
            assert any(n == "tool.completed" and d["tool"] == "update_cart_item" for n, d in evs)
            assert "quantity **2**" in "".join(d["content"] for n, d in evs if n == "message.delta")

            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Add one more"
            )
            assert "quantity **3**" in "".join(d["content"] for n, d in evs if n == "message.delta")

            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Remove the last item"
            )
            assert any(n == "tool.completed" and d["tool"] == "remove_cart_item" for n, d in evs)

            # Verify deterministic cart tool events were persisted in conversation_tool_events!
            det = await client.get(
                f"/api/genie/conversations/{conv_id}", headers={"Authorization": f"Bearer {jwt_token}"}
            )
            recorded_tools = {e["tool_name"] for e in det.json()["tool_events"]}
            assert {"view_cart", "update_cart_item", "remove_cart_item"} <= recorded_tools

            # 7. Dual-approval flow: qty 7 * ₹343 + ₹35 = ₹2,436 (> ₹400 budget AND > ₹2,000 threshold).
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0001", "quantity": 7}),
                tool_step("preview_order", {}),
                # Even if the LLM aggressively attempts direct place_order right after preview, gate BLOCKS it!
                tool_step("place_order", {"confirmation_id": "tg_conf_fake_llm_attempt"}),
                text_step("Please review the preview and approve the budget override first."),
            )
            resp, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Add 7 D0001 and preview order"
            )
            assert any(n == "order.preview" for n, _ in evs)
            assert any(n == "approval.required" and d["type"] == "budget_override" for n, d in evs)
            assert any(n == "tool.failed" and d["tool"] == "place_order" and d["status"] == "blocked" for n, d in evs)
            assert not any(n == "order.placed" for n, _ in evs)
            # Raw confirmation ID MUST NOT appear in SSE output or LLM prompt!
            assert "tg_conf_" not in resp.text
            for call_msgs, _ in fake_llm.calls:
                for m in call_msgs:
                    if m.role == "tool":
                        assert "tg_conf_" not in (m.content or "")

            # DB stores encrypted ciphertext only (never raw tg_conf_).
            db_eng = create_engine(_assert_safe_test_db())
            with db_eng.connect() as conn:
                enc_row = conn.execute(
                    text(
                        "SELECT encrypted_confirmation_id, preview_summary, approval_state "
                        "FROM genie.pending_order_actions WHERE conversation_id = :cid ORDER BY created_at DESC LIMIT 1"
                    ),
                    {"cid": conv_id},
                ).mappings().one()
            assert "tg_conf_" not in enc_row["encrypted_confirmation_id"]
            assert "tg_conf_" not in json.dumps(enc_row["preview_summary"])
            assert enc_row["approval_state"] == "AWAITING_BUDGET_APPROVAL"

            # Ambiguous reply stays at budget gate.
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="maybe yes?"
            )
            assert any(n == "clarification.required" for n, _ in evs)
            assert not any(n == "order.placed" for n, _ in evs)

            # Approve budget override -> transitions to HIGH_VALUE gate (does NOT place order!).
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="approve budget"
            )
            assert any(n == "tool.completed" and d["tool"] == "approve_budget_override" for n, d in evs)
            assert any(n == "approval.required" and d["type"] == "high_value" for n, d in evs)
            assert not any(n == "order.placed" for n, _ in evs)

            # Approve high-value -> transitions to ORDER_CONFIRMATION gate (does NOT place order!).
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="approve high-value"
            )
            assert any(n == "tool.completed" and d["tool"] == "approve_high_value" for n, d in evs)
            assert any(n == "order.confirmation.required" for n, _ in evs)
            assert not any(n == "order.placed" for n, _ in evs)

            # Explicit final "confirm" places the REAL order through MCP!
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="confirm"
            )
            placed_ev = next(d for n, d in evs if n == "order.placed")
            order_id = placed_ev["order_id"]
            assert placed_ev["status"] == "PLACED"
            assert placed_ev["budget_override_used"] is True
            assert placed_ev["high_value_confirmed"] is True

            # 8. Track and cancel order via real MCP tools.
            fake_llm.push(
                tool_step("track_order", {"order_id": order_id}),
                tool_step("cancel_order", {"order_id": order_id, "reason": "Genie E2E test"}),
                text_step("Your order has been cancelled."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Track and cancel my order"
            )
            assert any(n == "tool.completed" and d["tool"] == "track_order" for n, d in evs)
            assert any(n == "order.cancelled" for n, _ in evs)

            # 9. Gate protection against cart-edit phrasing, explicit cancel invalidation,
            #    and stale-preview rejection when cart changed out-of-band via MCP.
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                tool_step("preview_order", {}),
                text_step("Preview ready."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Add D0001 and preview"
            )
            assert any(n == "order.preview" for n, _ in evs)

            # Ambiguous cart-edit phrase while at approval gate stays safely blocked at gate.
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Make it two"
            )
            assert any(n == "clarification.required" for n, _ in evs)

            # Explicit cancel invalidates pending confirmation in DB.
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="cancel"
            )
            assert not any(n == "order.placed" for n, _ in evs)
            with db_eng.connect() as conn:
                st = conn.execute(
                    text("SELECT approval_state FROM genie.pending_order_actions WHERE conversation_id = :cid ORDER BY created_at DESC LIMIT 1"),
                    {"cid": conv_id},
                ).scalar()
            assert st == "INVALIDATED"

            # Expired preview cannot place order.
            fake_llm.push(
                tool_step("preview_order", {}),
                text_step("Fresh preview ready."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Preview my order"
            )
            assert any(n == "order.preview" for n, _ in evs)
            with db_eng.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE genie.pending_order_actions SET expires_at = :exp "
                        "WHERE conversation_id = :cid AND approval_state IN ('AWAITING_BUDGET_APPROVAL','AWAITING_HIGH_VALUE_APPROVAL','AWAITING_ORDER_CONFIRMATION')"
                    ),
                    {"cid": conv_id, "exp": datetime.now(timezone.utc) - timedelta(minutes=2)},
                )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="confirm"
            )
            assert not any(n == "order.placed" for n, _ in evs)
            with db_eng.connect() as conn:
                exp_st = conn.execute(
                    text("SELECT approval_state FROM genie.pending_order_actions WHERE conversation_id = :cid ORDER BY created_at DESC LIMIT 1"),
                    {"cid": conv_id},
                ).scalar()
            assert exp_st == "EXPIRED"

            # Out-of-band cart modification invalidates backend confirmation even if Genie holds a preview.
            fake_llm.push(
                tool_step("preview_order", {}),
                text_step("Ready for confirmation."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Preview my order again"
            )
            assert any(n == "order.preview" for n, _ in evs)
            async with httpx.AsyncClient(timeout=15.0) as ext:
                mod = await ext.post(
                    f"{API_URL}/api/cart/items",
                    headers={"Authorization": f"Bearer {jwt_token}"},
                    json={"dish_id": "D0001", "quantity": 1},
                )
                assert mod.status_code == 201
            # Cart total is ₹378 (<= ₹400 budget), so state is AWAITING_ORDER_CONFIRMATION.
            # Cross-state "approve budget" reply stays safely AMBIGUOUS at the confirmation gate!
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="approve budget"
            )
            assert any(n == "clarification.required" for n, _ in evs)
            assert not any(n == "order.placed" for n, _ in evs)

            # Final "confirm" against out-of-band modified cart must be rejected by Commerce API!
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="confirm"
            )
            assert any(n == "tool.failed" and d["tool"] == "place_order" for n, d in evs)
            assert not any(n == "order.placed" for n, _ in evs)
            db_eng.dispose()

            # 10. LLM provider error surfaces gracefully over SSE without leaking secrets.
            fake_llm.push(LLMProviderError("LLM_RATE_LIMITED", "Rate limited, please retry."))
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="Actually, show North Indian options."
            )
            assert any(n == "error" and d["code"] == "LLM_RATE_LIMITED" for n, d in evs)


@pytest.mark.asyncio
async def test_explicit_total_budget_guardrail_and_item_substitution() -> None:
    cfg = _make_settings()
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        fake_llm = ScriptedLLMProvider([])
        app.state.llm_provider_override = fake_llm
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # Saved default_budget=500 so Commerce API allows ₹378, while explicit per-message cap is ₹350.
            jwt_token, _ = await _register_user(diet="veg", allergens=["peanut"], budget=500)

            # 1. Dish D0001 (₹343) + ₹35 delivery = ₹378 > ₹350 explicit cap -> deterministically reverted!
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                text_step("That dish exceeds ₹350 including delivery."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, message="order something spicy under ₹350"
            )
            conv_id = dict(evs)["conversation.created"]["conversation_id"]
            assert any(
                n == "tool.failed"
                and d.get("tool") == "add_to_cart"
                and d.get("status") == "blocked"
                and "₹378" in d.get("error", "")
                and "₹35" in d.get("error", "")
                for n, d in evs
            ), evs

            async with httpx.AsyncClient(timeout=15.0) as ext:
                cart_after = (
                    await ext.get(f"{API_URL}/api/cart", headers={"Authorization": f"Bearer {jwt_token}"})
                ).json()
                assert cart_after["items"] == [], f"Over-budget dish was not reverted: {cart_after}"

                # 2. If over-budget item is already in cart, preview_order must NOT open confirmation gate.
                ins = await ext.post(
                    f"{API_URL}/api/cart/items",
                    headers={"Authorization": f"Bearer {jwt_token}"},
                    json={"dish_id": "D0001", "quantity": 1},
                )
                assert ins.status_code == 201

            fake_llm.push(
                tool_step("preview_order", {}),
                text_step("Total exceeds ₹350 including delivery."),
            )
            _, evs = await _stream_chat(
                client, jwt_token=jwt_token, conversation_id=conv_id, message="preview my order under ₹350"
            )
            assert any(n == "tool.failed" and d.get("tool") == "preview_order" and d.get("status") == "blocked" for n, d in evs), evs
            assert any(n == "clarification.required" and d.get("reason") == "explicit_budget_exceeded" for n, d in evs), evs
            assert not any(n == "order.confirmation.required" for n, _ in evs), evs

            db_eng = create_engine(_assert_safe_test_db())
            with db_eng.connect() as conn:
                blocked_rows = conn.execute(
                    text(
                        "SELECT count(*) FROM genie.conversation_tool_events "
                        "WHERE conversation_id = :cid AND execution_status = 'blocked' "
                        "AND output_summary->>'error_code' = 'EXPLICIT_BUDGET_EXCEEDED'"
                    ),
                    {"cid": conv_id},
                ).scalar()
                active_pending = conn.execute(
                    text(
                        "SELECT count(*) FROM genie.pending_order_actions "
                        "WHERE conversation_id = :cid AND approval_state IN ('AWAITING_BUDGET_APPROVAL','AWAITING_HIGH_VALUE_APPROVAL','AWAITING_ORDER_CONFIRMATION')"
                    ),
                    {"cid": conv_id},
                ).scalar()
            db_eng.dispose()
            assert blocked_rows >= 2
            assert active_pending == 0

            # 3. Item substitution (replace_item): find a second safe veg dish from R001 <= ₹300.
            async with httpx.AsyncClient(timeout=15.0) as ext:
                menu_resp = await ext.get(
                    f"{API_URL}/api/restaurants/R001/menu?diet=veg&exclude_allergens=peanut"
                )
                assert menu_resp.status_code == 200
                alt_dish = next(
                    d for d in menu_resp.json()["items"]
                    if d["id"] != "D0001" and d["is_available"] is True and d["price"] <= 300
                )

            # Raise explicit turn budget to ₹500 (still <= saved default_budget=500).
            # Replacing D0001 (₹343) with alt_dish (<=₹300) should leave ONLY alt_dish in cart!
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": alt_dish["id"], "quantity": 1}),
                text_step(f"Replaced with {alt_dish['name']}."),
            )
            _, evs = await _stream_chat(
                client,
                jwt_token=jwt_token,
                conversation_id=conv_id,
                message=f"replace it with {alt_dish['name']} under ₹500",
            )
            assert any(n == "tool.completed" and d.get("tool") == "add_to_cart" for n, d in evs), evs
            async with httpx.AsyncClient(timeout=15.0) as ext:
                cart_sub = (
                    await ext.get(f"{API_URL}/api/cart", headers={"Authorization": f"Bearer {jwt_token}"})
                ).json()
            assert len(cart_sub["items"]) == 1, f"Old item was not removed on replace: {cart_sub['items']}"
            assert cart_sub["items"][0]["dish_id"] == alt_dish["id"]

            # Failed substitution (nonveg D0002 rejected by backend guardrail) must leave alt_dish safely in cart!
            fake_llm.push(
                tool_step("add_to_cart", {"dish_id": "D0002", "quantity": 1}),
                text_step("Cannot replace with a non-veg dish."),
            )
            _, evs = await _stream_chat(
                client,
                jwt_token=jwt_token,
                conversation_id=conv_id,
                message="swap it for dish D0002",
            )
            assert any(n == "tool.failed" and d.get("tool") == "add_to_cart" for n, d in evs), evs
            async with httpx.AsyncClient(timeout=15.0) as ext:
                cart_keep = (
                    await ext.get(f"{API_URL}/api/cart", headers={"Authorization": f"Bearer {jwt_token}"})
                ).json()
            assert len(cart_keep["items"]) == 1
            assert cart_keep["items"][0]["dish_id"] == alt_dish["id"]
