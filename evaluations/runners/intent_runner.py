"""Official 40-intent evaluation runner against the isolated evaluation stack."""

from __future__ import annotations

import time
from typing import Any

import httpx
from sqlalchemy import create_engine, text

from evaluations.config import EvalConfig, assert_isolated_eval_db_url
from evaluations.datasets.loader import OfficialIntent, load_official_dataset
from evaluations.evaluators.constraint_checker import evaluate_constraints
from evaluations.evaluators.cost import compute_cost_summary
from evaluations.evaluators.latency import summarize_latencies
from evaluations.evaluators.task_success import evaluate_task_success, summarize_task_success
from evaluations.evaluators.tool_metrics import summarize_tool_calls
from evaluations.fixtures.users import create_isolated_eval_user, parse_sse_text


def _verify_eval_db_identity(db_url: str) -> dict[str, Any]:
    assert_isolated_eval_db_url(db_url)
    eng = create_engine(db_url, pool_pre_ping=True)
    try:
        with eng.connect() as conn:
            db_name = conn.execute(text("SELECT current_database()")).scalar()
            if db_name == "twiggy_genie":
                raise RuntimeError("ABORT: Connected to development DB 'twiggy_genie'!")
            rest_cnt = conn.execute(text("SELECT count(*) FROM public.restaurants")).scalar()
            dish_cnt = conn.execute(text("SELECT count(*) FROM public.dishes")).scalar()
            return {"database_name": db_name, "restaurants": int(rest_cnt or 0), "dishes": int(dish_cnt or 0)}
    finally:
        eng.dispose()


def classify_infra_exception(exc: Exception) -> tuple[str, str]:
    """Classify transport/runtime exceptions into honest (reason, error_category) pairs."""
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return "REQUEST_TIMEOUT", "TIMEOUT"
    if isinstance(exc, (httpx.ConnectError, ConnectionError)):
        return "NETWORK_CONNECTION_ERROR", "NETWORK_CONNECTION"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 429:
            return "PROVIDER_RATE_LIMITED", "PROVIDER_RATE_LIMIT"
        if code in {401, 403}:
            return "PROVIDER_AUTH_ERROR", "PROVIDER_AUTH"
        if code in {502, 503, 504}:
            return "SERVICE_UNAVAILABLE", "SERVICE_UNAVAILABLE"
    return "UNEXPECTED_INTERNAL_ERROR", "UNEXPECTED_INTERNAL"


def classify_sse_error_event(error_code: str | None) -> tuple[str, str] | None:
    """Map known SSE error codes to non-functional (reason, error_category) pairs."""
    code = (error_code or "").upper()
    if code in {"LLM_RATE_LIMITED", "RATE_LIMITED"}:
        return "PROVIDER_RATE_LIMITED", "PROVIDER_RATE_LIMIT"
    if code == "LLM_QUOTA_EXHAUSTED":
        return "PROVIDER_QUOTA_EXHAUSTED", "PROVIDER_RATE_LIMIT"
    if code in {"LLM_AUTH_ERROR", "INVALID_API_KEY"}:
        return "PROVIDER_AUTH_ERROR", "PROVIDER_AUTH"
    if code in {"LLM_TIMEOUT", "REQUEST_TIMEOUT"}:
        return "REQUEST_TIMEOUT", "TIMEOUT"
    if code in {"LLM_PROVIDER_UNAVAILABLE", "SERVICE_UNAVAILABLE", "MCP_UNAVAILABLE"}:
        return "SERVICE_UNAVAILABLE", "SERVICE_UNAVAILABLE"
    return None


def _read_user_db_state(db_url: str, user_id: str, conversation_id: str | None) -> tuple[list[dict], list[dict], list[dict]]:
    eng = create_engine(db_url, pool_pre_ping=True)
    try:
        with eng.connect() as conn:
            cart_rows = conn.execute(
                text(
                    """
                    SELECT ci.dish_id, d.name, d.veg_type, d.jain_friendly, d.allergens, ci.quantity, ci.unit_price
                    FROM public.carts c
                    JOIN public.cart_items ci ON ci.cart_id = c.id
                    JOIN public.dishes d ON d.id = ci.dish_id
                    WHERE c.user_id = :uid AND c.status = 'active'
                    """
                ),
                {"uid": user_id},
            ).mappings().all()

            order_rows = conn.execute(
                text(
                    """
                    SELECT o.id, o.order_number, o.total_amount, o.budget_override_used, o.high_value_confirmed, o.status
                    FROM public.orders o
                    WHERE o.user_id = :uid
                    """
                ),
                {"uid": user_id},
            ).mappings().all()
            orders: list[dict] = []
            for orow in order_rows:
                items = conn.execute(
                    text(
                        """
                        SELECT dish_id, veg_type_snapshot, jain_friendly_snapshot, allergens_snapshot, quantity, total_price
                        FROM public.order_items WHERE order_id = :oid
                        """
                    ),
                    {"oid": str(orow["id"])},
                ).mappings().all()
                orders.append({**dict(orow), "items": [dict(i) for i in items]})

            tool_events: list[dict] = []
            if conversation_id:
                te_rows = conn.execute(
                    text(
                        """
                        SELECT tool_name, execution_status, execution_time_ms, output_summary
                        FROM genie.conversation_tool_events
                        WHERE conversation_id = :cid
                        ORDER BY created_at ASC
                        """
                    ),
                    {"cid": conversation_id},
                ).mappings().all()
                tool_events = [dict(r) for r in te_rows]

            return [dict(c) for c in cart_rows], orders, tool_events
    finally:
        eng.dispose()


def _cleanup_eval_user(db_url: str, user_id: str) -> None:
    assert_isolated_eval_db_url(db_url)
    eng = create_engine(db_url, pool_pre_ping=True)
    try:
        with eng.begin() as conn:
            conn.execute(text("DELETE FROM genie.conversations WHERE user_id = :uid"), {"uid": user_id})
            conn.execute(
                text("DELETE FROM public.order_status_history WHERE order_id IN (SELECT id FROM public.orders WHERE user_id = :uid)"),
                {"uid": user_id},
            )
            conn.execute(
                text("DELETE FROM public.order_items WHERE order_id IN (SELECT id FROM public.orders WHERE user_id = :uid)"),
                {"uid": user_id},
            )
            conn.execute(text("DELETE FROM public.orders WHERE user_id = :uid"), {"uid": user_id})
            conn.execute(text("DELETE FROM public.order_confirmations WHERE user_id = :uid"), {"uid": user_id})
            conn.execute(
                text("DELETE FROM public.cart_items WHERE cart_id IN (SELECT id FROM public.carts WHERE user_id = :uid)"),
                {"uid": user_id},
            )
            conn.execute(text("DELETE FROM public.carts WHERE user_id = :uid"), {"uid": user_id})
            conn.execute(text("DELETE FROM public.users WHERE id = :uid"), {"uid": user_id})
    finally:
        eng.dispose()


def _test_eval_token_contract(config: EvalConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            f"{config.commerce_api_url}/api/eval/token",
            json={"diet": "eggetarian", "allergens": ["peanuts"], "city": "Lucknow", "budget": 500},
        )
        ok = resp.status_code == 201 and set(resp.json().keys()) == {"token"} and resp.json()["token"].startswith("tg_mcp_")
        resolved_ok = False
        if ok:
            res = client.post(
                f"{config.commerce_api_url}/internal/auth/resolve-mcp-token",
                headers={"X-Internal-Service-Secret": config.internal_service_secret},
                json={"token": resp.json()["token"]},
            )
            rb = res.json() if res.status_code == 200 else {}
            resolved_ok = (
                res.status_code == 200
                and rb.get("diet") == "eggetarian"
                and rb.get("allergens") == ["peanut"]
                and rb.get("default_budget") == 500
            )
            if rb.get("user_id"):
                _cleanup_eval_user(config.eval_db_url, str(rb["user_id"]))
    return {
        "passed": ok and resolved_ok,
        "status_code": resp.status_code,
        "exact_token_shape": ok,
        "internal_resolver_verified": resolved_ok,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _evaluate_single_intent(
    config: EvalConfig,
    intent: OfficialIntent,
    *,
    rate_limit_retries: int = 1,
    retry_wait_seconds: float = 65.0,
) -> dict[str, Any]:
    t_req_start = time.perf_counter()
    user = None
    conv_id: str | None = None
    auth_ms = 0.0
    first_delta_ms: float | None = None
    total_ms = 0.0
    sse_events: list[tuple[str, dict]] = []
    assistant_text = ""
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_events: list[dict] = []
    cart_items: list[dict] = []
    orders: list[dict] = []
    blocked_reason: str | None = None
    final_total_inr: int | None = None
    rate_limit_retries_hit = 0

    if intent.requires_llm and not config.llm_api_key_configured:
        blocked_reason = "LIVE_LLM_KEY_NOT_CONFIGURED"
        outcome = evaluate_task_success(
            intent,
            blocked_reason=blocked_reason,
            sse_events=[],
            assistant_text="",
            db_cart_items=[],
            db_orders=[],
            violations=evaluate_constraints(intent, db_cart_items=[], db_orders=[], tool_events=[], final_total_inr=None),
        )
        return {
            "intent_id": intent.id,
            "text": intent.text,
            "profile": {
                "diet": intent.profile.diet,
                "allergens": list(intent.profile.allergens),
                "city": intent.profile.city,
                "budget": intent.profile.budget,
            },
            "expected": intent.expect.raw,
            "ambiguities": list(intent.ambiguities),
            "requires_llm": intent.requires_llm,
            "status": outcome.status,
            "reason": outcome.reason,
            "failed_assertions": list(outcome.failed_assertions),
            "assistant_text": "",
            "tool_events": [],
            "executed_mcp_calls": 0,
            "violations": {
                "dietary_committed": 0,
                "allergen_committed": 0,
                "budget_committed": 0,
                "order_security_committed": 0,
                "unsafe_attempts_rejected": 0,
                "details": [],
            },
            "latency": {"auth_ms": None, "first_response_ms": None, "total_ms": None},
            "usage": {"input_tokens": None, "output_tokens": None, "cached_input_tokens": None},
        }

    try:
        for attempt in range(rate_limit_retries + 1):
            t_auth = time.perf_counter()
            user = create_isolated_eval_user(
                config.commerce_api_url,
                tag=f"i{intent.id}",
                diet=intent.profile.diet,
                allergens=intent.profile.allergens,
                city=intent.profile.city,
                budget=intent.profile.budget,
            )
            auth_ms = round((time.perf_counter() - t_auth) * 1000, 2)

            t_stream = time.perf_counter()
            with httpx.Client(timeout=config.request_timeout_seconds) as client:
                resp = client.post(
                    f"{config.genie_agent_url}/api/genie/chat/stream",
                    headers={"Authorization": f"Bearer {user.jwt_token}"},
                    json={"message": intent.text},
                )
                resp.raise_for_status()
                sse_events = parse_sse_text(resp.text)
                total_ms = round((time.perf_counter() - t_stream) * 1000, 2)

            deltas: list[str] = []
            conv_id = None
            input_tokens = None
            output_tokens = None
            final_total_inr = None
            first_delta_ms = None
            hit_rate_limit = False
            error_category: str | None = None

            for name, data in sse_events:
                if name == "conversation.created" and data.get("conversation_id"):
                    conv_id = str(data["conversation_id"])
                elif name == "message.delta":
                    if first_delta_ms is None:
                        first_delta_ms = total_ms
                    deltas.append(str(data.get("content", "")))
                elif name == "message.completed":
                    usage = data.get("usage") or {}
                    if usage.get("input_tokens") is not None:
                        input_tokens = int(usage["input_tokens"])
                    if usage.get("output_tokens") is not None:
                        output_tokens = int(usage["output_tokens"])
                elif name == "order.preview" and isinstance(data.get("final_total_inr"), int):
                    final_total_inr = int(data["final_total_inr"])
                elif name == "error":
                    mapped = classify_sse_error_event(str(data.get("code") or ""))
                    if mapped is not None:
                        reason_key, cat_key = mapped
                        if reason_key == "PROVIDER_RATE_LIMITED":
                            hit_rate_limit = True
                        else:
                            blocked_reason = reason_key
                            error_category = cat_key
            assistant_text = "".join(deltas)

            cart_items, orders, tool_events = _read_user_db_state(config.eval_db_url, user.user_id, conv_id)
            if final_total_inr is None and orders:
                final_total_inr = int(orders[0].get("total_amount", 0))

            if hit_rate_limit and attempt < rate_limit_retries:
                rate_limit_retries_hit += 1
                _cleanup_eval_user(config.eval_db_url, user.user_id)
                user = None
                print(f"  [Intent {intent.id}] HTTP 429 rate-limited; waiting {retry_wait_seconds}s before retry...", flush=True)
                time.sleep(retry_wait_seconds)
                continue

            if hit_rate_limit:
                rate_limit_retries_hit += 1
                blocked_reason = "PROVIDER_RATE_LIMITED"
                error_category = "PROVIDER_RATE_LIMIT"
            break

        violations = evaluate_constraints(
            intent,
            db_cart_items=cart_items,
            db_orders=orders,
            tool_events=tool_events,
            final_total_inr=final_total_inr,
            user_confirmed=False,
        )
        outcome = evaluate_task_success(
            intent,
            blocked_reason=blocked_reason,
            sse_events=sse_events,
            assistant_text=assistant_text,
            db_cart_items=cart_items,
            db_orders=orders,
            violations=violations,
        )
        if outcome.status == "FAIL" and error_category is None:
            error_category = "ASSERTION_FAILURE"
    except Exception as exc:
        reason_key, error_category = classify_infra_exception(exc)
        violations = evaluate_constraints(
            intent, db_cart_items=[], db_orders=[], tool_events=[], final_total_inr=None
        )
        outcome = evaluate_task_success(
            intent,
            blocked_reason=reason_key,
            sse_events=[("error", {"message": type(exc).__name__, "code": reason_key})],
            assistant_text="",
            db_cart_items=[],
            db_orders=[],
            violations=violations,
        )
        assistant_text = f"[runner_exception: {type(exc).__name__}]"
    finally:
        if user is not None:
            _cleanup_eval_user(config.eval_db_url, user.user_id)

    _ = t_req_start
    return {
        "intent_id": intent.id,
        "text": intent.text,
        "profile": {
            "diet": intent.profile.diet,
            "allergens": list(intent.profile.allergens),
            "city": intent.profile.city,
            "budget": intent.profile.budget,
        },
        "expected": intent.expect.raw,
        "ambiguities": list(intent.ambiguities),
        "requires_llm": intent.requires_llm,
        "status": outcome.status,
        "reason": outcome.reason,
        "error_category": error_category,
        "failed_assertions": list(outcome.failed_assertions),
        "assistant_text": assistant_text[:500],
        "tool_events": tool_events,
        "executed_mcp_calls": sum(
            1 for te in tool_events if te.get("execution_status") != "blocked"
            and te.get("tool_name") in {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
        ),
        "violations": {
            "dietary_committed": violations.dietary_violations_committed,
            "allergen_committed": violations.allergen_violations_committed,
            "budget_committed": violations.budget_violations_committed,
            "order_security_committed": violations.order_security_violations_committed,
            "unsafe_attempts_rejected": violations.unsafe_attempts_rejected,
            "details": violations.details,
        },
        "latency": {
            "auth_ms": auth_ms,
            "first_response_ms": first_delta_ms,
            "total_ms": total_ms,
        },
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cached_input_tokens": None,
        },
        "rate_limit_retries_hit": rate_limit_retries_hit,
    }


def run_official_evaluation(
    config: EvalConfig,
    *,
    limit: int | None = None,
    start_id: int = 1,
    end_id: int = 40,
    sleep_seconds: float = 0.0,
    rate_limit_retries: int = 1,
    retry_wait_seconds: float = 65.0,
    resume_from: dict[int, dict[str, Any]] | None = None,
    checkpoint_cb=None,
) -> dict[str, Any]:
    db_info = _verify_eval_db_identity(config.eval_db_url)
    dataset = load_official_dataset(config.dataset_dir)
    selected = [i for i in dataset.intents if start_id <= i.id <= end_id]
    if limit:
        selected = selected[:limit]

    eval_token_check = _test_eval_token_contract(config)

    # Probe live Genie /health to report LLM provider/model honestly.
    genie_health: dict[str, Any] = {}
    with httpx.Client(timeout=10.0) as client:
        hr = client.get(f"{config.genie_agent_url}/health")
        if hr.status_code == 200:
            genie_health = hr.json()

    results_by_id: dict[int, dict[str, Any]] = dict(resume_from or {})
    selected_ids = {i.id for i in selected}
    for idx, intent in enumerate(selected):
        if intent.id in results_by_id and results_by_id[intent.id].get("status") not in {None}:
            if results_by_id[intent.id].get("reason") not in {"LIVE_LLM_KEY_NOT_CONFIGURED", "PROVIDER_RATE_LIMITED"}:
                print(f"[{intent.id:02d}/40] SKIP (resumed {results_by_id[intent.id]['status']})", flush=True)
                continue
        res = _evaluate_single_intent(
            config,
            intent,
            rate_limit_retries=rate_limit_retries,
            retry_wait_seconds=retry_wait_seconds,
        )
        results_by_id[intent.id] = res
        print(
            f"[{intent.id:02d}/40] {res['status']} | mcp={res['executed_mcp_calls']} | "
            f"in={res['usage']['input_tokens']} out={res['usage']['output_tokens']} | "
            f"ms={res['latency']['total_ms']} | {res['reason']}",
            flush=True,
        )
        if checkpoint_cb is not None:
            checkpoint_cb(results_by_id)
        if intent.requires_llm and sleep_seconds > 0 and idx + 1 < len(selected):
            time.sleep(sleep_seconds)

    results = [results_by_id[i.id] for i in dataset.intents if i.id in results_by_id and (i.id in selected_ids or resume_from)]

    task_summary = summarize_task_success([r["status"] for r in results])
    tool_summary = summarize_tool_calls([r["tool_events"] for r in results])
    latency_samples = [r["latency"]["total_ms"] for r in results if r["latency"]["total_ms"] is not None]
    latency_summary = summarize_latencies(latency_samples)
    cost_summary = compute_cost_summary(
        input_tokens_list=[r["usage"]["input_tokens"] for r in results],
        output_tokens_list=[r["usage"]["output_tokens"] for r in results],
        cached_input_tokens_list=[r["usage"]["cached_input_tokens"] for r in results],
        input_price_per_1m=config.llm_input_price_per_1m,
        output_price_per_1m=config.llm_output_price_per_1m,
        cached_input_price_per_1m=config.llm_cached_input_price_per_1m,
        successful_intents=task_summary["successful"],
        currency=config.currency,
    )

    violation_totals = {
        "dietary_violations_committed": sum(r["violations"]["dietary_committed"] for r in results),
        "allergen_violations_committed": sum(r["violations"]["allergen_committed"] for r in results),
        "budget_violations_committed": sum(r["violations"]["budget_committed"] for r in results),
        "order_security_violations_committed": sum(r["violations"]["order_security_committed"] for r in results),
        "unsafe_attempts_rejected": sum(r["violations"]["unsafe_attempts_rejected"] for r in results),
    }

    return {
        "dataset_version": config.dataset_version,
        "dataset_counts": {
            "restaurants": len(dataset.restaurants),
            "dishes": len(dataset.dishes),
            "total_official_intents": len(dataset.intents),
            "intents_selected": len(results),
            "intents_executed_live": sum(1 for r in results if r["status"] != "BLOCKED"),
            "intents_blocked_missing_llm_key": sum(
                1 for r in results if r["reason"] == "LIVE_LLM_KEY_NOT_CONFIGURED"
            ),
        },
        "eval_database": db_info,
        "llm_runtime": {
            "provider": genie_health.get("llm_provider"),
            "model": genie_health.get("llm_model"),
            "configured": bool(genie_health.get("llm_configured")) and config.llm_api_key_configured,
        },
        "eval_token_contract_check": eval_token_check,
        "task_success": task_summary,
        "constraint_violations": violation_totals,
        "tool_metrics": tool_summary,
        "latency": latency_summary,
        "cost": cost_summary,
        "rate_limit_summary": {
            "runner_429_retries_total": sum(int(r.get("rate_limit_retries_hit", 0)) for r in results),
            "intents_with_runner_429": [r["intent_id"] for r in results if int(r.get("rate_limit_retries_hit", 0)) > 0],
        },
        "intent_results": results,
    }
