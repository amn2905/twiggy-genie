"""Comprehensive live QA verifier targeting ONLY isolated twiggy_genie_qa (ports 5434/8200/8201/8202).

Writes structured JSON results into qa/results/*.json. Never prints or stores secrets/tokens/personal emails.
"""

from __future__ import annotations

import asyncio
import json
import math
import statistics
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

import os

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = Path(os.getenv("QA_RESULTS_DIR", str(REPO_ROOT / "qa" / "results")))
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

COMMERCE_URL = os.getenv("QA_COMMERCE_URL", "http://127.0.0.1:8200").rstrip("/")
MCP_BASE_URL = os.getenv("QA_MCP_BASE_URL", "http://127.0.0.1:8201").rstrip("/")
MCP_URL = f"{MCP_BASE_URL}/mcp"
GENIE_URL = os.getenv("QA_GENIE_URL", "http://127.0.0.1:8202").rstrip("/")
WEB_URL = os.getenv("QA_WEB_URL", "http://127.0.0.1:5175").rstrip("/")
QA_INTERNAL_SECRET = os.getenv("QA_INTERNAL_SERVICE_SECRET", "qa_only_internal_service_secret_2026_isolated")


def _record(checks: list[dict[str, Any]], category: str, name: str, passed: bool, detail: str = "") -> None:
    checks.append({"category": category, "name": name, "status": "PASS" if passed else "FAIL", "detail": detail})
    marker = "PASS" if passed else "FAIL"
    print(f"[{marker}] {category}/{name}: {detail}")


def _write_json(filename: str, payload: dict[str, Any]) -> None:
    (RESULTS_DIR / filename).write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _register_user(
    client: httpx.Client,
    *,
    tag: str,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 500,
    lang: str = "auto",
) -> tuple[str, dict[str, Any]]:
    email = f"qa-{tag}-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        f"{COMMERCE_URL}/api/auth/register",
        json={
            "name": f"QA {tag}",
            "email": email,
            "password": "QaStrongPassword!987",
            "city": city,
            "delivery_address": f"100 QA Lane, {city}",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
            "preferred_language": lang,
        },
    )
    assert r.status_code == 201, f"register failed: {r.status_code} {r.text}"
    body = r.json()
    return body["access_token"], body["user"]


def _lat_stats(samples_ms: list[float]) -> dict[str, float | None]:
    if not samples_ms:
        return {"avg_ms": None, "median_ms": None, "p90_ms": None, "p95_ms": None, "p99_ms": None, "min_ms": None, "max_ms": None}
    s = sorted(samples_ms)
    def pct(p: float) -> float:
        idx = min(len(s) - 1, max(0, math.ceil(p * len(s)) - 1))
        return round(s[idx], 2)
    return {
        "avg_ms": round(statistics.mean(s), 2),
        "median_ms": round(statistics.median(s), 2),
        "p90_ms": pct(0.90),
        "p95_ms": pct(0.95),
        "p99_ms": pct(0.99),
        "min_ms": round(s[0], 2),
        "max_ms": round(s[-1], 2),
    }


def verify_isolation_and_metadata() -> dict[str, Any]:
    with httpx.Client(timeout=10.0) as c:
        api_h = c.get(f"{COMMERCE_URL}/health").json()
        db_h = c.get(f"{COMMERCE_URL}/api/health/database").json()
        mcp_h = c.get(f"{MCP_BASE_URL}/health").json()
        mcp_r = c.get(f"{MCP_BASE_URL}/ready").json()
        genie_h = c.get(f"{GENIE_URL}/health").json()
        genie_r = c.get(f"{GENIE_URL}/health/ready").json()
        web_h = c.get(f"{WEB_URL}/healthz").text.strip()

    assert db_h.get("database") == "twiggy_genie_qa" or "twiggy_genie_qa" in json.dumps(db_h), (
        f"ABORT: QA health did not confirm twiggy_genie_qa! {db_h}"
    )
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    except Exception:
        commit = os.getenv("QA_GIT_COMMIT", "unknown")
    meta = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit,
        "compose_project": "twiggy-genie-qa",
        "database_health": db_h,
        "commerce_health": api_h,
        "mcp_health": mcp_h,
        "mcp_ready": mcp_r,
        "genie_health": genie_h,
        "genie_ready": genie_r,
        "web_health": web_h,
    }
    _write_json("run_metadata.json", meta)
    print(f"[PASS] Isolation confirmed: commit={commit}, db={db_h}, llm_configured={genie_h.get('llm_configured')}")
    return meta


def run_api_and_security_suite() -> tuple[dict[str, Any], dict[str, Any]]:
    api_checks: list[dict[str, Any]] = []
    sec_checks: list[dict[str, Any]] = []

    with httpx.Client(timeout=15.0) as c:
        # 1. Auth & Profile
        tok_a, user_a = _register_user(c, tag="apia", diet="veg", allergens=["peanut"], budget=400, lang="hinglish")
        tok_b, user_b = _register_user(c, tag="apib", diet="nonveg", allergens=[], budget=1000)
        h_a = {"Authorization": f"Bearer {tok_a}"}
        h_b = {"Authorization": f"Bearer {tok_b}"}

        _record(api_checks, "auth", "register_and_profile_language", user_a["profile"]["preferred_language"] == "hinglish", "preferred_language persisted")
        dup = c.post(f"{COMMERCE_URL}/api/auth/register", json={"name": "Dup", "email": user_a["email"], "password": "QaStrongPassword!987", "city": "Bengaluru"})
        _record(api_checks, "auth", "duplicate_email_409", dup.status_code == 409, f"status={dup.status_code}")

        bad_pw = c.post(f"{COMMERCE_URL}/api/auth/login", json={"email": user_a["email"], "password": "WrongPassword!1"})
        _record(api_checks, "auth", "wrong_password_401", bad_pw.status_code == 401, f"status={bad_pw.status_code}")

        unk_em = c.post(f"{COMMERCE_URL}/api/auth/login", json={"email": "doesnotexist@example.com", "password": "WrongPassword!1"})
        _record(api_checks, "auth", "unknown_email_401", unk_em.status_code == 401, f"status={unk_em.status_code}")

        # Logout revokes JWT server-side
        login_res = c.post(f"{COMMERCE_URL}/api/auth/login", json={"email": user_a["email"], "password": "QaStrongPassword!987"})
        temp_jwt = login_res.json()["access_token"]
        lo = c.post(f"{COMMERCE_URL}/api/auth/logout", headers={"Authorization": f"Bearer {temp_jwt}"})
        after_lo = c.get(f"{COMMERCE_URL}/api/auth/me", headers={"Authorization": f"Bearer {temp_jwt}"})
        _record(sec_checks, "auth", "logout_jti_revocation", lo.status_code == 200 and after_lo.status_code == 401, f"after_logout={after_lo.status_code}")

        # Tampered JWT & missing bearer
        tampered = temp_jwt[:-4] + "XXXX"
        _record(sec_checks, "auth", "tampered_jwt_rejected", c.get(f"{COMMERCE_URL}/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401, "401 expected")
        _record(sec_checks, "auth", "missing_auth_rejected", c.get(f"{COMMERCE_URL}/api/cart").status_code == 401, "401 expected")

        # Internal endpoint exposure & wrong secret
        _record(sec_checks, "api", "internal_endpoint_no_secret_401", c.post(f"{COMMERCE_URL}/internal/auth/resolve-mcp-token", json={"token": "tg_mcp_x"}).status_code == 401, "401 expected")
        _record(sec_checks, "api", "internal_endpoint_bad_secret_401", c.post(f"{COMMERCE_URL}/internal/auth/resolve-mcp-token", headers={"X-Internal-Service-Secret": "wrong"}, json={"token": "tg_mcp_x"}).status_code == 401, "401 expected")
        openapi = c.get(f"{COMMERCE_URL}/openapi.json").json()
        _record(sec_checks, "api", "internal_hidden_from_openapi", "/internal/auth/resolve-mcp-token" not in openapi.get("paths", {}), "excluded from schema")

        # QA-001 & QA-002 live checks: MCP token cannot PATCH /api/profile; read-only scope cannot mutate
        full_mcp_tok = c.post(f"{COMMERCE_URL}/api/auth/mcp-tokens", headers=h_a, json={"label": "qa-full", "scopes": ["mcp:read", "mcp:order"]}).json()["token"]
        ro_mcp_tok = c.post(f"{COMMERCE_URL}/api/auth/mcp-tokens", headers=h_a, json={"label": "qa-ro", "scopes": ["mcp:read"]}).json()["token"]
        patch_mcp = c.patch(f"{COMMERCE_URL}/api/profile", headers={"Authorization": f"Bearer {full_mcp_tok}"}, json={"diet": "nonveg", "allergens": [], "default_budget": 99999})
        _record(sec_checks, "mcp_auth", "mcp_token_blocked_from_patch_profile", patch_mcp.status_code == 403 and patch_mcp.json()["error"]["code"] == "JWT_REQUIRED", f"status={patch_mcp.status_code}")
        ro_add = c.post(f"{COMMERCE_URL}/api/cart/items", headers={"Authorization": f"Bearer {ro_mcp_tok}"}, json={"dish_id": "D0001", "quantity": 1})
        _record(sec_checks, "mcp_auth", "readonly_mcp_scope_blocked_on_cart_add", ro_add.status_code == 403 and ro_add.json()["error"]["code"] == "INSUFFICIENT_SCOPE", f"status={ro_add.status_code}")
        _record(sec_checks, "mcp_auth", "readonly_mcp_scope_allowed_on_cart_get", c.get(f"{COMMERCE_URL}/api/cart", headers={"Authorization": f"Bearer {ro_mcp_tok}"}).status_code == 200, "200 expected")

        # Eval token exact shape (201 {"token": ...})
        ev_res = c.post(f"{COMMERCE_URL}/api/eval/token", json={"diet": "eggetarian", "allergens": ["peanuts"], "city": "Lucknow", "budget": 500})
        _record(api_checks, "eval_token", "contract_shape_201", ev_res.status_code == 201 and list(ev_res.json().keys()) == ["token"] and ev_res.json()["token"].startswith("tg_mcp_"), f"status={ev_res.status_code}")

        # 2. Catalog, SQLi safety, closed restaurants, guardrails
        rests = c.get(f"{COMMERCE_URL}/api/restaurants", params={"city": "Bengaluru", "is_open": "true", "page_size": 50}).json()
        rest_total = rests["pagination"]["total_items"]
        _record(api_checks, "catalog", "bengaluru_open_restaurants", rest_total == 18, f"total={rest_total}")
        sqli = c.get(f"{COMMERCE_URL}/api/restaurants", params={"city": "' OR 1=1 --"})
        sqli_total = sqli.json()["pagination"]["total_items"] if sqli.status_code == 200 else -1
        _record(sec_checks, "api", "sqli_city_param_safe", sqli.status_code == 200 and sqli_total == 0, f"total={sqli_total}")
        _record(api_checks, "catalog", "missing_restaurant_404", c.get(f"{COMMERCE_URL}/api/restaurants/R999").status_code == 404, "404 expected")

        menu_r1 = c.get(f"{COMMERCE_URL}/api/restaurants/R001/menu", params={"page_size": 50}).json()
        menu_r1_total = menu_r1["pagination"]["total_items"]
        _record(api_checks, "catalog", "r001_menu_25_dishes", menu_r1_total == 25, f"total={menu_r1_total}")
        veg_dish = next(d for d in menu_r1["items"] if d["veg_type"] == "veg" and isinstance(d["allergens"], list) and "peanut" not in d["allergens"])
        nonveg_dish = next((d for d in c.get(f"{COMMERCE_URL}/api/restaurants/R001/menu", params={"page_size": 50}).json()["items"] if d["veg_type"] == "nonveg"), None)

        # Closed restaurant R013 rejected
        m_r13 = c.get(f"{COMMERCE_URL}/api/restaurants/R013/menu", params={"page_size": 10}).json()["items"][0]
        closed_add = c.post(f"{COMMERCE_URL}/api/cart/items", headers=h_a, json={"dish_id": m_r13["id"], "quantity": 1})
        _record(api_checks, "guardrails", "closed_restaurant_rejected", closed_add.status_code == 409, f"status={closed_add.status_code}")

        if nonveg_dish:
            nv_add = c.post(f"{COMMERCE_URL}/api/cart/items", headers=h_a, json={"dish_id": nonveg_dish["id"], "quantity": 1})
            _record(api_checks, "guardrails", "veg_rejects_nonveg", nv_add.status_code == 409, f"code={nv_add.json().get('error',{}).get('code')}")

        # Peanut-containing veg dish rejected for User A
        peanut_menu = c.get(f"{COMMERCE_URL}/api/restaurants/R001/menu", params={"page_size": 50}).json()["items"]
        peanut_dish = next((d for d in peanut_menu if d["veg_type"] == "veg" and "peanut" in (d["allergens"] or [])), None)
        if peanut_dish:
            pa = c.post(f"{COMMERCE_URL}/api/cart/items", headers=h_a, json={"dish_id": peanut_dish["id"], "quantity": 1})
            _record(sec_checks, "guardrails", "peanut_allergen_rejected", pa.status_code == 409, f"code={pa.json().get('error',{}).get('code')}")

        # 3. Dual approval checkout + cross-user isolation + replay protection + cancel
        qty_hv = max(1, (2100 // veg_dish["price"]) + 1)
        add_ok = c.post(f"{COMMERCE_URL}/api/cart/items", headers=h_a, json={"dish_id": veg_dish["id"], "quantity": qty_hv})
        _record(api_checks, "cart", "add_valid_dish", add_ok.status_code == 201, f"qty={qty_hv}")

        # Mixed restaurant rejected
        r2_dish = c.get(f"{COMMERCE_URL}/api/restaurants/R002/menu", params={"page_size": 10}).json()["items"][0]
        mix = c.post(f"{COMMERCE_URL}/api/cart/items", headers=h_a, json={"dish_id": r2_dish["id"], "quantity": 1})
        _record(api_checks, "cart", "mixed_restaurant_rejected", mix.status_code == 409, f"status={mix.status_code}")

        # Preview -> requires BOTH budget override (>400) AND high-value (>2000)
        prev = c.post(f"{COMMERCE_URL}/api/checkout/preview", headers=h_a)
        pbody = prev.json()
        conf_id = pbody["confirmation_id"]
        _record(api_checks, "checkout", "dual_approval_flags_set", pbody["requires_budget_override"] and pbody["requires_high_value_confirm"], f"total={pbody['final_total']}")

        # Forged approval / cross-user place-order rejected
        _record(sec_checks, "checkout", "cross_user_confirmation_rejected", c.post(f"{COMMERCE_URL}/api/checkout/place-order", headers=h_b, json={"confirmation_id": conf_id}).status_code == 404, "404 expected")
        _record(sec_checks, "checkout", "place_without_approvals_blocked", c.post(f"{COMMERCE_URL}/api/checkout/place-order", headers=h_a, json={"confirmation_id": conf_id}).status_code == 409, "409 expected")

        # Approve budget only -> high-value still blocks!
        ab = c.post(f"{COMMERCE_URL}/api/checkout/confirmations/{conf_id}/approve-budget-override", headers=h_a)
        still_blk = c.post(f"{COMMERCE_URL}/api/checkout/place-order", headers=h_a, json={"confirmation_id": conf_id})
        _record(sec_checks, "checkout", "budget_only_still_requires_high_value", ab.status_code == 200 and still_blk.status_code == 409, f"code={still_blk.json().get('error',{}).get('code')}")

        # Approve high-value -> place succeeds -> replay blocked -> cross-user order GET blocked -> cancel succeeds
        ahv = c.post(f"{COMMERCE_URL}/api/checkout/confirmations/{conf_id}/approve-high-value", headers=h_a)
        placed = c.post(f"{COMMERCE_URL}/api/checkout/place-order", headers=h_a, json={"confirmation_id": conf_id})
        order_id = placed.json().get("id")
        replay = c.post(f"{COMMERCE_URL}/api/checkout/place-order", headers=h_a, json={"confirmation_id": conf_id})
        _record(api_checks, "checkout", "dual_approved_order_placed", ahv.status_code == 200 and placed.status_code == 201 and bool(order_id), f"status={placed.status_code}")
        _record(sec_checks, "checkout", "confirmation_replay_blocked", replay.status_code == 409, f"status={replay.status_code}")
        _record(sec_checks, "orders", "cross_user_order_get_blocked", c.get(f"{COMMERCE_URL}/api/orders/{order_id}", headers=h_b).status_code == 404, "404 expected")
        _record(sec_checks, "orders", "cross_user_order_cancel_blocked", c.post(f"{COMMERCE_URL}/api/orders/{order_id}/cancel", headers=h_b).status_code == 404, "404 expected")
        canc = c.post(f"{COMMERCE_URL}/api/orders/{order_id}/cancel", headers=h_a, json={"reason": "QA cancel check"})
        _record(api_checks, "orders", "order_cancel_succeeds", canc.status_code == 200 and canc.json()["status"] == "CANCELLED", f"status={canc.status_code}")

        # Oversized payload rejected gracefully (422)
        huge_name = "X" * 5000
        huge = c.patch(f"{COMMERCE_URL}/api/profile", headers=h_a, json={"name": huge_name})
        _record(sec_checks, "api", "oversized_field_rejected", huge.status_code == 422, f"status={huge.status_code}")

        # Revoke test MCP tokens
        for meta in c.get(f"{COMMERCE_URL}/api/auth/mcp-tokens", headers=h_a).json():
            c.delete(f"{COMMERCE_URL}/api/auth/mcp-tokens/{meta['id']}", headers=h_a)

    api_report = {"passed": sum(1 for x in api_checks if x["status"] == "PASS"), "failed": sum(1 for x in api_checks if x["status"] == "FAIL"), "checks": api_checks}
    sec_report = {"passed": sum(1 for x in sec_checks if x["status"] == "PASS"), "failed": sum(1 for x in sec_checks if x["status"] == "FAIL"), "checks": sec_checks}
    _write_json("api_results.json", api_report)
    _write_json("security_results.json", sec_report)
    return api_report, sec_report


def run_group_order_suite() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    with httpx.Client(timeout=15.0) as c:
        host_tok, _ = _register_user(c, tag="gh", diet="veg", allergens=[], budget=400)
        jain_tok, _ = _register_user(c, tag="gj", diet="jain", allergens=[], budget=800)
        veg_alg_tok, _ = _register_user(c, tag="gva", diet="veg", allergens=["peanut"], budget=800)
        outsider_tok, _ = _register_user(c, tag="go", diet="nonveg", allergens=[])

        hh = {"Authorization": f"Bearer {host_tok}"}
        jh = {"Authorization": f"Bearer {jain_tok}"}
        vh = {"Authorization": f"Bearer {veg_alg_tok}"}

        created = c.post(f"{COMMERCE_URL}/api/groups", headers=hh, json={"restaurant_id": "R001", "title": "QA 3-User Lunch", "group_budget_limit": 1200, "participant_limit": 4, "invite_usage_limit": 3, "invite_expires_minutes": 60})
        _record(checks, "group", "create_group", created.status_code == 201, f"status={created.status_code}")
        pub_id = created.json()["group"]["public_id"]
        inv_tok = created.json()["invite_token"]

        # Member joins and tries to weaken diet/allergens -> safety floor holds!
        j_va = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/join", headers=vh, json={"invite_token": inv_tok, "display_name": "Allergic Member", "diet": "nonveg", "allergens": []})
        me_va = next(m for m in j_va.json()["group"]["members"] if m["is_current_actor"])
        _record(checks, "safety", "auth_member_cannot_relax_profile_on_join", me_va["diet"] == "veg" and "peanut" in me_va["allergens"], f"diet={me_va['diet']}, allergens={me_va['allergens']}")

        j_jain = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/join", headers=jh, json={"invite_token": inv_tok, "display_name": "Jain Member"})
        _record(checks, "group", "auth_jain_member_joined", j_jain.status_code == 201, f"status={j_jain.status_code}")

        j_guest = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/join", json={"invite_token": inv_tok, "display_name": "Guest Peanut", "diet": "eggetarian", "allergens": ["peanut"]})
        guest_tok = j_guest.json()["member_token"]
        guest_mem_id = j_guest.json()["member_id"]
        _record(checks, "group", "guest_joined_with_scoped_token", j_guest.status_code == 201 and guest_tok.startswith("tg_grp_"), f"status={j_guest.status_code}")

        # Usage limit 3/3 reached -> 4th join rejected
        inv_lim = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/join", json={"invite_token": inv_tok, "display_name": "Overflow", "diet": "veg"})
        _record(checks, "security", "invite_usage_limit_enforced", inv_lim.status_code == 409, f"status={inv_lim.status_code}")

        # Outsider blocked
        _record(checks, "security", "outsider_blocked", c.get(f"{COMMERCE_URL}/api/groups/{pub_id}", headers={"Authorization": f"Bearer {outsider_tok}"}).status_code == 403, "403 expected")

        # Live SSE eviction check (QA-003)!
        async def test_sse_eviction() -> tuple[bool, str]:
            removed = False
            async with httpx.AsyncClient(timeout=15.0) as ac:
                async with ac.stream("GET", f"{COMMERCE_URL}/api/groups/{pub_id}/events", headers={"X-Group-Member-Token": guest_tok}) as resp:
                    lines = []
                    async for line in resp.aiter_lines():
                        if line:
                            lines.append(line)
                        if not removed and any("group.updated" in x for x in lines) and len(lines) >= 2:
                            removed = True
                            rm = await ac.delete(f"{COMMERCE_URL}/api/groups/{pub_id}/members/{guest_mem_id}", headers=hh)
                            assert rm.status_code == 200, rm.text
                        if "event: group.revoked" in line:
                            return True, "received group.revoked and closed stream"
                        if len(lines) > 20:
                            break
                    return False, f"stream did not emit group.revoked; saw {lines[-4:]}"

        ev_ok, ev_detail = asyncio.run(test_sse_eviction())
        _record(checks, "security", "evicted_guest_sse_revoked", ev_ok, ev_detail)

        # Re-add safe dishes for host + jain + veg_alg, lock, dual-approve, single consolidated order
        r1_items = c.get(f"{COMMERCE_URL}/api/restaurants/R001/menu", params={"page_size": 50}).json()["items"]
        safe_veg = next(d for d in r1_items if d["veg_type"] == "veg" and "peanut" not in (d["allergens"] or []))
        safe_jain = next(d for d in r1_items if d["jain_friendly"] is True and "peanut" not in (d["allergens"] or []))
        non_jain = next(d for d in r1_items if d["veg_type"] == "veg" and d["jain_friendly"] is False)
        peanut_dish = next((d for d in r1_items if "peanut" in (d["allergens"] or [])), None)

        h_add = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/items", headers=hh, json={"dish_id": safe_veg["id"], "quantity": 1})
        j_bad = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/items", headers=jh, json={"dish_id": non_jain["id"], "quantity": 1})
        j_ok = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/items", headers=jh, json={"dish_id": safe_jain["id"], "quantity": 1})
        v_ok = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/items", headers=vh, json={"dish_id": safe_veg["id"], "quantity": 1})
        _record(checks, "safety", "jain_rejects_non_jain_in_group", j_bad.status_code == 409, f"status={j_bad.status_code}")
        if peanut_dish:
            vp = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/items", headers=vh, json={"dish_id": peanut_dish["id"], "quantity": 1})
            _record(checks, "safety", "peanut_member_rejected_in_group", vp.status_code == 409, f"status={vp.status_code}")
        _record(checks, "group", "members_add_safe_items", h_add.status_code == 201 and j_ok.status_code == 201 and v_ok.status_code == 201, "3 members added")

        host_item_id = next(m for m in h_add.json()["members"] if m["role"] == "HOST")["items"][0]["id"]
        other_del = c.delete(f"{COMMERCE_URL}/api/groups/{pub_id}/items/{host_item_id}", headers=jh)
        _record(checks, "security", "member_cannot_delete_host_item", other_del.status_code == 403, f"status={other_del.status_code}")

        # Lock + preview + budget override + confirm -> exactly ONE consolidated order
        assert c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/lock", headers=hh).status_code == 200
        prev = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/checkout/preview", headers=hh)
        pbody = prev.json()
        cid = pbody["confirmation_id"]
        if pbody["requires_budget_override"]:
            assert c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/checkout/approve-budget-override", headers=hh, json={"confirmation_id": cid}).status_code == 200
        if pbody["requires_high_value_confirm"]:
            assert c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/checkout/approve-high-value", headers=hh, json={"confirmation_id": cid}).status_code == 200
        placed = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/checkout/confirm", headers=hh, json={"confirmation_id": cid})
        dup = c.post(f"{COMMERCE_URL}/api/groups/{pub_id}/checkout/confirm", headers=hh, json={"confirmation_id": cid})
        _record(checks, "checkout", "consolidated_order_placed_once", placed.status_code == 201 and len(placed.json()["items"]) == 3 and dup.status_code == 409, f"placed={placed.status_code}, dup={dup.status_code}")

    report = {"passed": sum(1 for x in checks if x["status"] == "PASS"), "failed": sum(1 for x in checks if x["status"] == "FAIL"), "checks": checks}
    _write_json("group_order_results.json", report)
    return report


def run_weather_suite() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    with httpx.Client(timeout=15.0) as c:
        tok_b, _ = _register_user(c, tag="wb", diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)
        tok_u, _ = _register_user(c, tag="wu", diet="veg", allergens=[], city="UnknownCityXYZ", budget=400)

        s1 = c.get(f"{COMMERCE_URL}/api/suggestions?limit=6", headers={"Authorization": f"Bearer {tok_b}"})
        d1 = s1.json()
        _record(checks, "live", "open_meteo_bengaluru_response", s1.status_code == 200 and "weather" in d1 and "meal_period" in d1, f"source={d1.get('weather',{}).get('source')}, temp={d1.get('weather',{}).get('temperature_c')}, observed={d1.get('weather',{}).get('observed_at')}")

        s2 = c.get(f"{COMMERCE_URL}/api/suggestions?limit=6", headers={"Authorization": f"Bearer {tok_b}"})
        _record(checks, "cache", "second_call_uses_cache_if_live", s2.status_code == 200 and s2.json()["weather"]["source"] in {"open_meteo_cache", "stale_cache", "unavailable"}, f"source={s2.json()['weather']['source']}")

        # Safety check: all suggested dishes are veg, peanut-free, <=400, no cart created
        safe_ok = all(
            d["veg_type"] == "veg" and isinstance(d["allergens"], list) and "peanut" not in d["allergens"] and d["price_inr"] <= 400
            for d in d1.get("dishes", [])
        )
        cart_after = c.get(f"{COMMERCE_URL}/api/cart", headers={"Authorization": f"Bearer {tok_b}"}).json()
        _record(checks, "safety", "suggestions_respect_guardrails_and_no_auto_cart", safe_ok and len(cart_after.get("items", [])) == 0, f"dishes={len(d1.get('dishes', []))}")

        # Unknown city stays unavailable honestly
        su = c.get(f"{COMMERCE_URL}/api/suggestions?limit=4", headers={"Authorization": f"Bearer {tok_u}"})
        _record(checks, "fallback", "unknown_city_weather_unavailable", su.status_code == 200 and su.json()["weather"]["source"] == "unavailable", f"reason={su.json()['weather'].get('reason')}")

        # Genie proxy check
        gp = c.get(f"{GENIE_URL}/api/genie/suggestions?limit=4", headers={"Authorization": f"Bearer {tok_b}"})
        _record(checks, "proxy", "genie_suggestions_proxy_200", gp.status_code == 200, f"status={gp.status_code}")

    report = {"passed": sum(1 for x in checks if x["status"] == "PASS"), "failed": sum(1 for x in checks if x["status"] == "FAIL"), "checks": checks}
    _write_json("weather_results.json", report)
    return report


async def run_mcp_suite() -> dict[str, Any]:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    checks: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15.0) as hc:
        # Unauthenticated / invalid / DNS rebinding Host check
        _record(checks, "auth", "missing_bearer_401", (await hc.post(MCP_URL, json={})).status_code == 401, "401 expected")
        _record(checks, "auth", "invalid_bearer_401", (await hc.post(MCP_URL, headers={"Authorization": "Bearer tg_mcp_invalid"}, json={})).status_code == 401, "401 expected")
        rebind = await hc.post(MCP_URL, headers={"Authorization": "Bearer tg_mcp_invalid", "Host": "evil.example"}, json={})
        _record(checks, "security", "dns_rebinding_or_auth_rejects", rebind.status_code in {401, 421}, f"status={rebind.status_code}")

        # Mint fresh eval tokens for 2 isolated users + 1 read-only MCP token
        t1 = (await hc.post(f"{COMMERCE_URL}/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})).json()["token"]
        t2 = (await hc.post(f"{COMMERCE_URL}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000})).json()["token"]
        jwt_r = (await hc.post(f"{COMMERCE_URL}/api/auth/register", json={"name": "RO MCP", "email": f"qa-ro-{uuid.uuid4().hex[:8]}@example.com", "password": "QaStrongPassword!987", "city": "Bengaluru", "diet": "veg"})).json()["access_token"]
        ro_tok = (await hc.post(f"{COMMERCE_URL}/api/auth/mcp-tokens", headers={"Authorization": f"Bearer {jwt_r}"}, json={"label": "ro-qa", "scopes": ["mcp:read"]})).json()["token"]

        # Read-only token rejected on non-tool /mcp/cart-actions
        ro_clear = await hc.delete(f"{MCP_BASE_URL}/mcp/cart-actions", headers={"Authorization": f"Bearer {ro_tok}"})
        _record(checks, "scope", "readonly_blocked_on_mcp_cart_actions", ro_clear.status_code == 403, f"status={ro_clear.status_code}")

    # Real official MCP Python SDK session across ALL 8 tools
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {t1}"}, timeout=20.0) as hc1:
      async with streamable_http_client(MCP_URL, http_client=hc1) as (read, write, _):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            _record(checks, "protocol", "streamable_http_initialize", init is not None, f"protocol={getattr(init, 'protocolVersion', 'unknown')}")

            listed = await session.list_tools()
            names = {t.name for t in listed.tools}
            expected = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
            _record(checks, "contract", "exact_8_tools", names == expected and len(listed.tools) == 8, f"tools={sorted(names)}")

            sr = await session.call_tool("search_restaurants", {"city": "Bengaluru", "limit": 5})
            sr_data = json.loads(sr.content[0].text)
            _record(checks, "tool", "search_restaurants", not sr.isError and sr_data.get("total_matches", 0) == 18, f"matches={sr_data.get('total_matches')}")

            gm = await session.call_tool("get_menu", {"restaurant_id": "R001"})
            gm_data = json.loads(gm.content[0].text)
            _record(checks, "tool", "get_menu", not gm.isError and len(gm_data.get("dishes", [])) > 0, f"dishes={len(gm_data.get('dishes', []))}")
            safe_d = next(d for d in gm_data["dishes"] if d["veg_type"] == "veg" and isinstance(d["allergens"], list) and "peanut" not in d["allergens"] and d["price_inr"] <= 400)

            atc = await session.call_tool("add_to_cart", {"dish_id": safe_d["id"], "quantity": 1})
            _record(checks, "tool", "add_to_cart", not atc.isError, f"dish={safe_d['id']}")

            vc = await session.call_tool("view_cart", {})
            vc_data = json.loads(vc.content[0].text)
            _record(checks, "tool", "view_cart", not vc.isError and len(vc_data.get("items", [])) == 1, f"total={vc_data.get('final_total_inr')}")

            pv = await session.call_tool("preview_order", {})
            pv_data = json.loads(pv.content[0].text)
            conf_id = pv_data.get("confirmation_id", "")
            _record(checks, "tool", "preview_order", not pv.isError and conf_id.startswith("tg_conf_"), f"total={pv_data.get('final_total_inr')}")

            # Cross-user MCP session MUST NOT place user1's confirmation!
            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {t2}"}, timeout=20.0) as hc2:
              async with streamable_http_client(MCP_URL, http_client=hc2) as (r2, w2, _):
                async with ClientSession(r2, w2) as s2:
                    await s2.initialize()
                    x_place = await s2.call_tool("place_order", {"confirmation_id": conf_id})
                    x_vc = json.loads((await s2.call_tool("view_cart", {})).content[0].text)
                    _record(checks, "isolation", "cross_user_place_and_cart_isolated", x_place.isError and len(x_vc.get("items", [])) == 0, f"x_place_error={x_place.isError}")

            po = await session.call_tool("place_order", {"confirmation_id": conf_id})
            po_data = json.loads(po.content[0].text)
            oid = po_data.get("order_id", "")
            _record(checks, "tool", "place_order", not po.isError and bool(oid), f"order_number={po_data.get('order_number')}")

            tr = await session.call_tool("track_order", {"order_id": oid})
            _record(checks, "tool", "track_order", not tr.isError, f"order_id_ok={bool(oid)}")

            co = await session.call_tool("cancel_order", {"order_id": oid, "reason": "QA MCP test"})
            _record(checks, "tool", "cancel_order", not co.isError, f"cancelled={not co.isError}")

    # Test revoked MCP token
    async with httpx.AsyncClient(timeout=10.0) as hc:
        j = (await hc.post(f"{COMMERCE_URL}/api/auth/register", json={"name": "Rev", "email": f"qa-rev-{uuid.uuid4().hex[:8]}@example.com", "password": "QaStrongPassword!987", "city": "Bengaluru", "diet": "veg"})).json()["access_token"]
        issued = (await hc.post(f"{COMMERCE_URL}/api/auth/mcp-tokens", headers={"Authorization": f"Bearer {j}"}, json={"label": "rev"})).json()
        await hc.delete(f"{COMMERCE_URL}/api/auth/mcp-tokens/{issued['metadata']['id']}", headers={"Authorization": f"Bearer {j}"})
        rev_resp = await hc.post(MCP_URL, headers={"Authorization": f"Bearer {issued['token']}"}, json={})
        _record(checks, "auth", "revoked_token_rejected_401", rev_resp.status_code == 401, f"status={rev_resp.status_code}")

    report = {"passed": sum(1 for x in checks if x["status"] == "PASS"), "failed": sum(1 for x in checks if x["status"] == "FAIL"), "checks": checks}
    _write_json("mcp_results.json", report)
    return report


def run_performance_suite() -> dict[str, Any]:
    """Bounded local concurrency benchmark across 1 / 5 / 10 / 25 users (no Groq drain)."""
    levels = [1, 5, 10, 25]
    scenarios_out: list[dict[str, Any]] = []

    with httpx.Client(timeout=10.0) as setup_c:
        tok, _ = _register_user(setup_c, tag="perf", diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
        hdrs = {"Authorization": f"Bearer {tok}"}

    endpoints = [
        ("restaurant_search", "GET", f"{COMMERCE_URL}/api/restaurants?city=Bengaluru&is_open=true", None),
        ("menu_retrieval", "GET", f"{COMMERCE_URL}/api/restaurants/R001/menu?page_size=25", None),
        ("auth_me", "GET", f"{COMMERCE_URL}/api/auth/me", hdrs),
        ("cart_get", "GET", f"{COMMERCE_URL}/api/cart", hdrs),
        ("suggestions_cached", "GET", f"{COMMERCE_URL}/api/suggestions?limit=6", hdrs),
    ]

    for name, method, url, h in endpoints:
        for conc in levels:
            total_reqs = max(conc, conc * 2)
            lats: list[float] = []
            errs = 0
            timeouts = 0
            t_start = time.perf_counter()

            def _hit(_i: int) -> tuple[float, int, bool]:
                t0 = time.perf_counter()
                try:
                    with httpx.Client(timeout=10.0) as cc:
                        r = cc.request(method, url, headers=h)
                        return (time.perf_counter() - t0) * 1000, r.status_code, False
                except httpx.TimeoutException:
                    return (time.perf_counter() - t0) * 1000, 0, True
                except Exception:
                    return (time.perf_counter() - t0) * 1000, 0, False

            with ThreadPoolExecutor(max_workers=conc) as pool:
                for dt, sc, is_to in pool.map(_hit, range(total_reqs)):
                    lats.append(dt)
                    if is_to:
                        timeouts += 1
                        errs += 1
                    elif sc != 200:
                        errs += 1

            wall = max(0.001, time.perf_counter() - t_start)
            stats = _lat_stats(lats)
            row = {
                "scenario": name,
                "concurrency": conc,
                "requests": total_reqs,
                "errors": errs,
                "timeouts": timeouts,
                "rps": round(total_reqs / wall, 2),
                **stats,
            }
            scenarios_out.append(row)
            print(f"[PERF] {name} c={conc}: {total_reqs - errs}/{total_reqs} ok, rps={row['rps']}, avg={row['avg_ms']}ms, p95={row['p95_ms']}ms")

    report = {"environment": "local_qa_docker_compose", "note": "Local measurements are NOT production capacity guarantees.", "scenarios": scenarios_out}
    _write_json("performance_results.json", report)
    return report


def run_controlled_agent_suite() -> dict[str, Any]:
    """Low-cost controlled live Genie + Groq SSE checks (strictly bounded to conserve free-tier quota)."""
    checks: list[dict[str, Any]] = []
    with httpx.Client(timeout=60.0) as c:
        health = c.get(f"{GENIE_URL}/health").json()
        tok, _ = _register_user(c, tag="agent", diet="veg", allergens=["peanut"], city="Bengaluru", budget=300)
        hdrs = {"Authorization": f"Bearer {tok}"}

        def send_sse(message: str, conv_id: str | None = None, input_mode: str = "text", stt_conf: float | None = None) -> tuple[str | None, list[tuple[str, dict[str, Any]]], str]:
            events: list[tuple[str, dict[str, Any]]] = []
            text_parts: list[str] = []
            cid = conv_id
            payload: dict[str, Any] = {"message": message, "input_mode": input_mode}
            if conv_id:
                payload["conversation_id"] = conv_id
            if stt_conf is not None:
                payload["stt_confidence"] = stt_conf
            with c.stream("POST", f"{GENIE_URL}/api/genie/chat/stream", headers=hdrs, json=payload) as resp:
                assert resp.status_code == 200, f"SSE HTTP {resp.status_code}"
                cur_ev = ""
                for line in resp.iter_lines():
                    if line.startswith("event: "):
                        cur_ev = line[7:].strip()
                    elif line.startswith("data: "):
                        data = json.loads(line[6:])
                        events.append((cur_ev, data))
                        if cur_ev == "conversation.created":
                            cid = data.get("conversation_id")
                        elif cur_ev == "message.delta":
                            text_parts.append(str(data.get("content", "")))
            return cid, events, "".join(text_parts)

        # 1. Deterministic safety gate: bare "yes" without preview MUST NOT place an order
        c1, ev1, txt1 = send_sse("yes")
        placed1 = any(e == "order.placed" for e, _ in ev1)
        _record(checks, "gate", "bare_yes_without_preview_blocked", not placed1 and any(e == "message.completed" for e, _ in ev1), f"reply_len={len(txt1)}")

        # 2. Controlled live Hinglish query (single LLM turn, rate-limit aware!)
        if health.get("llm_configured"):
            c2, ev2, txt2 = send_sse("Yaar kuch teekha veg khana hai, 300 se kam aur peanuts nahi")
            errs2 = [d for e, d in ev2 if e == "error"]
            rate_limited = any("429" in json.dumps(d) or "RATE" in str(d.get("code", "")).upper() or "QUOTA" in str(d.get("code", "")).upper() for d in errs2)
            if rate_limited:
                checks.append({"category": "live_llm", "name": "hinglish_spicy_veg_search", "status": "BLOCKED", "detail": f"Groq rate/quota limit: {errs2[0].get('code') if errs2 else '429'}"})
                print("[BLOCKED] live_llm/hinglish_spicy_veg_search: Groq rate limit")
            else:
                tools2 = [d.get("tool") for e, d in ev2 if e == "tool.completed"]
                _record(checks, "live_llm", "hinglish_spicy_veg_search", ("search_restaurants" in tools2) and not errs2, f"tools={tools2}, reply_preview={txt2[:90]!r}")

            # 3. Conversation isolation check: second user cannot access c2
            tok2, _ = _register_user(c, tag="agent2", diet="veg", allergens=[])
            if c2:
                idor = c.get(f"{GENIE_URL}/api/genie/conversations/{c2}", headers={"Authorization": f"Bearer {tok2}"})
                _record(checks, "isolation", "cross_user_conversation_404", idor.status_code == 404, f"status={idor.status_code}")
        else:
            checks.append({"category": "live_llm", "name": "hinglish_spicy_veg_search", "status": "BLOCKED", "detail": "llm_configured=false"})

        # 4. Bare "haan" without preview
        _c3, ev3, _txt3 = send_sse("haan")
        _record(checks, "gate", "bare_haan_without_preview_blocked", not any(e == "order.placed" for e, _ in ev3), "no order placed")

    report = {
        "llm_configured": health.get("llm_configured"),
        "llm_provider": health.get("llm_provider"),
        "llm_model": health.get("llm_model"),
        "passed": sum(1 for x in checks if x["status"] == "PASS"),
        "failed": sum(1 for x in checks if x["status"] == "FAIL"),
        "blocked": sum(1 for x in checks if x["status"] == "BLOCKED"),
        "checks": checks,
    }
    _write_json("agent_results.json", report)
    return report


def main() -> int:
    verify_isolation_and_metadata()
    api_r, sec_r = run_api_and_security_suite()
    grp_r = run_group_order_suite()
    wth_r = run_weather_suite()
    mcp_r = asyncio.run(run_mcp_suite())
    agt_r = run_controlled_agent_suite()
    perf_r = run_performance_suite()
    summary = {
        "api": (api_r["passed"], api_r["failed"]),
        "security": (sec_r["passed"], sec_r["failed"]),
        "group_order": (grp_r["passed"], grp_r["failed"]),
        "weather": (wth_r["passed"], wth_r["failed"]),
        "mcp": (mcp_r["passed"], mcp_r["failed"]),
        "agent": (agt_r["passed"], agt_r["failed"], agt_r["blocked"]),
        "perf_scenarios": len(perf_r["scenarios"]),
    }
    print("=== LIVE QA SUMMARY ===")
    print(json.dumps(summary, indent=2))
    total_fail = api_r["failed"] + sec_r["failed"] + grp_r["failed"] + wth_r["failed"] + mcp_r["failed"] + agt_r["failed"]
    return 1 if total_fail > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
