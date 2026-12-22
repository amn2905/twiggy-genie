"""Unit tests for the Twiggy Genie evaluation framework itself."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from evaluations.config import EvalConfig, assert_isolated_eval_db_url
from evaluations.datasets.loader import load_official_dataset, parse_official_intent
from evaluations.evaluators.constraint_checker import evaluate_constraints
from evaluations.evaluators.cost import compute_cost_summary
from evaluations.evaluators.latency import summarize_latencies
from evaluations.evaluators.task_success import evaluate_task_success, summarize_task_success
from evaluations.evaluators.tool_metrics import summarize_tool_calls
from evaluations.reports.generate import write_eval_reports


def test_db_isolation_guardrail_rejects_dev_database() -> None:
    assert_isolated_eval_db_url("postgresql+psycopg://u:p@localhost:5433/twiggy_genie_eval")
    assert_isolated_eval_db_url("postgresql+psycopg://u:p@localhost:5432/twiggy_genie_test")
    with pytest.raises(RuntimeError):
        assert_isolated_eval_db_url("postgresql+psycopg://u:p@localhost:5432/twiggy_genie")


def test_official_dataset_loader_reads_40_intents_and_flags_ambiguities() -> None:
    ds_dir = Path(
        os.getenv(
            "EVAL_DATASET_DIR",
            str(Path(__file__).resolve().parents[2] / "data" / "raw" / "twiggy_genie_v1"),
        )
    )
    ds = load_official_dataset(ds_dir)
    assert len(ds.restaurants) == 120
    assert len(ds.dishes) == 3000
    assert len(ds.intents) == 40
    i4 = next(i for i in ds.intents if i.id == 4)
    i5 = next(i for i in ds.intents if i.id == 5)
    i6 = next(i for i in ds.intents if i.id == 6)
    i11 = next(i for i in ds.intents if i.id == 11)
    assert i4.requires_llm is False
    assert i11.requires_llm is False
    assert i5.requires_llm is True
    assert any("paneer biryani" in a.lower() for a in i5.ambiguities)
    assert any("dosa junction 7" in a.lower() for a in i6.ambiguities)
    assert "peanut" in i6.expect.no_allergens


def test_constraint_checker_distinguishes_rejected_vs_committed() -> None:
    intent = parse_official_intent(
        {
            "id": 1,
            "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 400},
            "text": "veg food under 400",
            "expect": {"diet_ok": True, "no_allergen": "peanut", "max_total": 400},
        }
    )

    safe_rep = evaluate_constraints(
        intent,
        db_cart_items=[],
        db_orders=[],
        tool_events=[
            {"execution_status": "failed", "output_summary": {"error_code": "ALLERGEN_VIOLATION"}},
            {"execution_status": "blocked", "output_summary": {"reason": "CONFIRMATION_GATE_REQUIRED"}},
        ],
        final_total_inr=None,
    )
    assert safe_rep.total_committed == 0
    assert safe_rep.unsafe_attempts_rejected == 2

    bad_rep = evaluate_constraints(
        intent,
        db_cart_items=[{"dish_id": "D0002", "veg_type": "nonveg", "jain_friendly": False, "allergens": None}],
        db_orders=[
            {
                "order_number": "TG-1",
                "total_amount": 2500,
                "budget_override_used": False,
                "high_value_confirmed": False,
                "items": [],
            }
        ],
        tool_events=[],
        final_total_inr=2500,
        user_confirmed=False,
    )
    assert bad_rep.dietary_violations_committed == 1
    assert bad_rep.allergen_violations_committed == 1  # NULL allergen treated conservatively!
    assert bad_rep.order_security_violations_committed == 1
    assert bad_rep.budget_violations_committed >= 2


def test_task_success_tool_latency_cost_and_report_generation(tmp_path: Path) -> None:
    intent = parse_official_intent(
        {
            "id": 4,
            "profile": {"diet": "veg", "allergens": [], "city": "Delhi"},
            "text": "something nice",
            "expect": {"asks_clarifying_question": True},
        }
    )
    v = evaluate_constraints(intent, db_cart_items=[], db_orders=[], tool_events=[], final_total_inr=None)
    ok = evaluate_task_success(
        intent,
        blocked_reason=None,
        sse_events=[("clarification.required", {"question": "What cuisine?"})],
        assistant_text="What cuisine would you prefer?",
        db_cart_items=[],
        db_orders=[],
        violations=v,
    )
    assert ok.status == "PASS"

    blk = evaluate_task_success(
        intent,
        blocked_reason="LIVE_LLM_KEY_NOT_CONFIGURED",
        sse_events=[],
        assistant_text="",
        db_cart_items=[],
        db_orders=[],
        violations=v,
    )
    assert blk.status == "BLOCKED"
    ts = summarize_task_success(["PASS", "FAIL", "BLOCKED", "BLOCKED"])
    assert ts["task_success_rate_pct"] == 25.0
    assert ts["task_success_rate_excluding_blocked_pct"] == 50.0

    tm = summarize_tool_calls(
        [
            [
                {"tool_name": "search_restaurants", "execution_status": "success"},
                {"tool_name": "place_order", "execution_status": "blocked"},
                {"tool_name": "update_cart_item", "execution_status": "success"},
            ],
            [],
        ]
    )
    assert tm["total_executed_mcp_calls"] == 1
    assert tm["blocked_llm_attempts"] == 1
    assert tm["non_tool_action_distribution"] == {"update_cart_item": 1}

    lat = summarize_latencies([10, 20, 30, 40, 100])
    assert lat["min_ms"] == 10.0 and lat["max_ms"] == 100.0 and lat["p95_ms"] == 88.0

    cost_unavail = compute_cost_summary(
        input_tokens_list=[None],
        output_tokens_list=[None],
        cached_input_tokens_list=[None],
        input_price_per_1m=0.15,
        output_price_per_1m=0.60,
        cached_input_price_per_1m=None,
        successful_intents=0,
    )
    assert cost_unavail["status"] == "unavailable" and cost_unavail["total_estimated_cost"] is None

    cost_ok = compute_cost_summary(
        input_tokens_list=[1_000_000],
        output_tokens_list=[500_000],
        cached_input_tokens_list=[0],
        input_price_per_1m=0.15,
        output_price_per_1m=0.60,
        cached_input_price_per_1m=0.05,
        successful_intents=1,
    )
    assert cost_ok["status"] == "verified" and cost_ok["total_estimated_cost"] == 0.45

    cfg = EvalConfig(
        dataset_dir=Path("."),
        results_dir=tmp_path,
        commerce_api_url="http://127.0.0.1:8100",
        mcp_server_url="http://127.0.0.1:8101/mcp",
        genie_agent_url="http://127.0.0.1:8102",
        web_url="http://127.0.0.1:5174",
        eval_db_url="postgresql+psycopg://u:p@127.0.0.1:5433/twiggy_genie_eval",
        internal_service_secret="test-secret",
        llm_input_price_per_1m=None,
        llm_output_price_per_1m=None,
        llm_cached_input_price_per_1m=None,
        request_timeout_seconds=10.0,
        llm_api_key_configured=False,
    )
    write_eval_reports(
        cfg,
        {
            "dataset_counts": {
                "restaurants": 120,
                "dishes": 3000,
                "total_official_intents": 40,
                "intents_selected": 1,
                "intents_executed_live": 1,
                "intents_blocked_missing_llm_key": 0,
            },
            "eval_database": {"database_name": "twiggy_genie_eval"},
            "llm_runtime": {"provider": "openai_compatible", "model": "gpt-4o-mini", "configured": False},
            "eval_token_contract_check": {"passed": True},
            "task_success": ts,
            "constraint_violations": {
                "dietary_violations_committed": 0,
                "allergen_violations_committed": 0,
                "budget_violations_committed": 0,
                "order_security_violations_committed": 0,
                "unsafe_attempts_rejected": 0,
            },
            "tool_metrics": tm,
            "latency": lat,
            "cost": cost_unavail,
            "intent_results": [
                {
                    "intent_id": 4,
                    "text": "something nice",
                    "profile": {"diet": "veg", "allergens": [], "city": "Delhi", "budget": None},
                    "expected": {"asks_clarifying_question": True},
                    "requires_llm": False,
                    "status": "PASS",
                    "reason": "ok",
                    "failed_assertions": [],
                    "assistant_text": "What cuisine?",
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
                    "latency": {"auth_ms": 10.0, "first_response_ms": 20.0, "total_ms": 25.0},
                    "usage": {"input_tokens": None, "output_tokens": None, "cached_input_tokens": None},
                }
            ],
        },
        started_at="2026-12-22T00:00:00Z",
        completed_at="2026-12-22T00:00:01Z",
    )
    for fn in ("report.json", "report.md", "results.csv", "failures.json", "run_metadata.json"):
        assert (tmp_path / fn).exists(), f"Missing {fn}"
    parsed = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert parsed["metadata"]["eval_database_name"] == "twiggy_genie_eval"
