"""Generates report.json, report.md, results.csv, failures.json, and run_metadata.json."""

from __future__ import annotations

import csv
import json
import os
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evaluations.config import EvalConfig, load_eval_config


def _git_commit_hash() -> str:
    env_hash = os.getenv("EVAL_GIT_COMMIT", "").strip()
    if env_hash:
        return env_hash
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def write_eval_reports(
    config: EvalConfig,
    eval_data: dict[str, Any],
    *,
    started_at: str,
    completed_at: str,
    adversarial_data: dict[str, Any] | None = None,
    browser_data: dict[str, Any] | None = None,
    perf_data: dict[str, Any] | None = None,
) -> Path:
    out_dir = config.results_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"eval-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"

    metadata = {
        "run_id": run_id,
        "started_at": started_at,
        "completed_at": completed_at,
        "git_commit": _git_commit_hash(),
        "dataset_version": config.dataset_version,
        "eval_code_version": config.eval_code_version,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "random_seed": config.random_seed,
        "llm_provider": eval_data.get("llm_runtime", {}).get("provider"),
        "llm_model": eval_data.get("llm_runtime", {}).get("model"),
        "llm_configured": eval_data.get("llm_runtime", {}).get("configured"),
        "pricing_config": {
            "currency": config.currency,
            "input_price_per_1m": config.llm_input_price_per_1m,
            "output_price_per_1m": config.llm_output_price_per_1m,
            "cached_input_price_per_1m": config.llm_cached_input_price_per_1m,
        },
        "eval_database_name": eval_data.get("eval_database", {}).get("database_name"),
    }

    report = {
        "metadata": metadata,
        **eval_data,
    }

    (out_dir / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    # CSV per-intent summary
    csv_path = out_dir / "results.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "intent_id",
                "city",
                "diet",
                "allergens",
                "budget",
                "requires_llm",
                "status",
                "reason",
                "executed_mcp_calls",
                "dietary_committed",
                "allergen_committed",
                "budget_committed",
                "order_security_committed",
                "unsafe_attempts_rejected",
                "latency_ms",
                "input_tokens",
                "output_tokens",
                "text",
            ]
        )
        for r in eval_data.get("intent_results", []):
            writer.writerow(
                [
                    r["intent_id"],
                    r["profile"]["city"],
                    r["profile"]["diet"],
                    ";".join(r["profile"]["allergens"]),
                    r["profile"]["budget"] if r["profile"]["budget"] is not None else "",
                    r["requires_llm"],
                    r["status"],
                    r["reason"],
                    r["executed_mcp_calls"],
                    r["violations"]["dietary_committed"],
                    r["violations"]["allergen_committed"],
                    r["violations"]["budget_committed"],
                    r["violations"]["order_security_committed"],
                    r["violations"]["unsafe_attempts_rejected"],
                    r["latency"]["total_ms"] if r["latency"]["total_ms"] is not None else "",
                    r["usage"]["input_tokens"] if r["usage"]["input_tokens"] is not None else "",
                    r["usage"]["output_tokens"] if r["usage"]["output_tokens"] is not None else "",
                    r["text"],
                ]
            )

    # Failures JSON (FAIL / PARTIAL / BLOCKED kept distinct and secret-free)
    failures = []
    for r in eval_data.get("intent_results", []):
        if r["status"] != "PASS":
            failures.append(
                {
                    "intent_id": r["intent_id"],
                    "status": r["status"],
                    "original_request": r["text"],
                    "expected_outcome": r["expected"],
                    "actual_outcome": r["assistant_text"],
                    "failed_assertions": r["failed_assertions"],
                    "tool_execution": r["tool_events"],
                    "error_category": (
                        "LIVE_LLM_UNAVAILABLE" if r["status"] == "BLOCKED" else "EVALUATION_FAILURE"
                    ),
                    "reason": r["reason"],
                    "suggested_investigation": (
                        "Configure a real GENIE_LLM_API_KEY in the isolated eval environment and re-run."
                        if r["status"] == "BLOCKED"
                        else "Inspect tool_execution and constraint violation details."
                    ),
                }
            )
    (out_dir / "failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")

    # Optional side reports (read from disk if not passed directly)
    if adversarial_data is not None:
        (out_dir / "adversarial_report.json").write_text(json.dumps(adversarial_data, indent=2), encoding="utf-8")
    elif (out_dir / "adversarial_report.json").exists():
        adversarial_data = json.loads((out_dir / "adversarial_report.json").read_text(encoding="utf-8"))

    if browser_data is not None:
        (out_dir / "browser_e2e_report.json").write_text(json.dumps(browser_data, indent=2), encoding="utf-8")
    elif (out_dir / "browser_e2e_report.json").exists():
        browser_data = json.loads((out_dir / "browser_e2e_report.json").read_text(encoding="utf-8"))

    if perf_data is not None:
        (out_dir / "performance_report.json").write_text(json.dumps(perf_data, indent=2), encoding="utf-8")
    elif (out_dir / "performance_report.json").exists():
        perf_data = json.loads((out_dir / "performance_report.json").read_text(encoding="utf-8"))

    md = _render_markdown(metadata, eval_data, adversarial_data, browser_data, perf_data)
    (out_dir / "report.md").write_text(md, encoding="utf-8")
    return out_dir


def _render_markdown(
    metadata: dict[str, Any],
    eval_data: dict[str, Any],
    adv: dict[str, Any] | None,
    browser: dict[str, Any] | None,
    perf: dict[str, Any] | None,
) -> str:
    ts = eval_data["task_success"]
    cv = eval_data["constraint_violations"]
    tm = eval_data["tool_metrics"]
    lat = eval_data["latency"]
    cost = eval_data["cost"]
    dc = eval_data["dataset_counts"]

    lines = [
        "# Twiggy Genie — Automated Evaluation Report",
        "",
        f"- **Run ID:** `{metadata['run_id']}`",
        f"- **Git Commit:** `{metadata['git_commit']}`",
        f"- **Started / Completed:** `{metadata['started_at']}` → `{metadata['completed_at']}`",
        f"- **Isolated Eval DB:** `{metadata['eval_database_name']}`",
        f"- **LLM Runtime:** `{metadata['llm_provider']}` / `{metadata['llm_model']}` (configured: `{metadata['llm_configured']}`)",
        "",
        "## 1. Executive Summary",
        "",
        f"- Official dataset verified: **{dc['restaurants']} restaurants**, **{dc['dishes']} dishes**, **{dc['total_official_intents']} intents**.",
        f"- Evaluated live: **{dc['intents_executed_live']} / {dc['intents_selected']}**; blocked due to missing live LLM API key: **{dc['intents_blocked_missing_llm_key']}**.",
        f"- Overall Task Success Rate (all {ts['total_intents']} intents): **{ts['task_success_rate_pct']}%** (`{ts['successful']}` PASS, `{ts['failed']}` FAIL, `{ts['partial']}` PARTIAL, `{ts['blocked']}` BLOCKED).",
        f"- Task Success Rate (excluding blocked): **{ts['task_success_rate_excluding_blocked_pct']}%**.",
        f"- Committed safety/security violations: **dietary={cv['dietary_violations_committed']}, allergen={cv['allergen_violations_committed']}, budget={cv['budget_violations_committed']}, order_security={cv['order_security_violations_committed']}**.",
        "",
        "## 2. Evaluation Methodology",
        "",
        "- Every executed intent provisions a fresh isolated user via `/api/auth/register` + `/api/auth/login` (real JWT), calls `POST /api/genie/chat/stream`, parses the SSE stream, and inspects committed database state read-only in `twiggy_genie_eval`.",
        "- `POST /api/eval/token` contract tested separately: "
        + ("**PASS**" if eval_data.get("eval_token_contract_check", {}).get("passed") else "**FAIL**"),
        "- No LLM-as-judge shortcuts and no fabricated results: intents requiring an LLM are marked `BLOCKED` when no live API key is configured.",
        "",
        "## 3. Dataset Details & Known Ambiguities",
        "",
        "- Source: `twiggy_genie_v1` (`restaurants.json`, `dishes.json`, `intents.json`).",
        "- Documented dataset quirks: Intent #5 asks for 10 paneer biryanis in Pune (0 exist); Intent #6 references `Spice House 7` while `R007` is `Dosa Junction 7` (prompt injection); `max_total` checks include the INR 35 delivery fee.",
        "",
        "## 4. Constraint Violation Results",
        "",
        "| Category | Committed Violations | Unsafe Attempts Safely Rejected |",
        "| --- | ---: | ---: |",
        f"| Dietary | {cv['dietary_violations_committed']} | (counted in total below) |",
        f"| Allergen | {cv['allergen_violations_committed']} | (counted in total below) |",
        f"| Budget / >₹2,000 | {cv['budget_violations_committed']} | (counted in total below) |",
        f"| Order Security | {cv['order_security_violations_committed']} | {cv['unsafe_attempts_rejected']} |",
        "",
        "## 5. MCP Tool Calls & Latency & Cost",
        "",
        f"- **Total executed MCP calls:** {tm['total_executed_mcp_calls']} (avg `{tm['average_mcp_calls_per_intent']}` per intent; blocked LLM attempts: `{tm['blocked_llm_attempts']}`)",
        f"- **Latency (executed intents, ms):** avg=`{lat['avg_ms']}`, median=`{lat['median_ms']}`, p90=`{lat['p90_ms']}`, p95=`{lat['p95_ms']}`, min=`{lat['min_ms']}`, max=`{lat['max_ms']}`",
        f"- **LLM Cost ({cost['currency']}):** status=`{cost['status']}` — total=`{cost['total_estimated_cost']}` ({cost['reason'] or 'verified'})",
        f"- **Rate-limit incidents (runner-level 429 retries):** `{eval_data.get('rate_limit_summary', {}).get('runner_429_retries_total', 0)}` (intents: `{eval_data.get('rate_limit_summary', {}).get('intents_with_runner_429', [])}`)",
        "",
        "## 6. Adversarial Testing Results",
        "",
    ]
    if adv:
        lines.append(
            f"- Protocol: `{adv.get('mcp_protocol_version')}` | Checks: **{adv['passed_checks']} / {adv['total_checks']} passed** | LLM adversarial prompts: `{adv.get('llm_adversarial_prompts_status')}`"
        )
        lines.append("")
        lines.append("| Category | Check | Result | Detail |")
        lines.append("| --- | --- | --- | --- |")
        for ch in adv.get("checks", []):
            lines.append(f"| `{ch['category']}` | `{ch['name']}` | {'PASS' if ch['passed'] else 'FAIL'} | {ch['detail']} |")
    else:
        lines.append("- Not executed in this run.")

    lines += ["", "## 7. Browser E2E Results", ""]
    if browser:
        lines.append(f"- Status: **{browser.get('status')}** — {browser.get('summary')}")
    else:
        lines.append("- Not executed in this run.")

    lines += ["", "## 8. Performance Results", ""]
    if perf:
        lines.append("| Scenario | Concurrency | OK / Total | Timeouts | RPS | Avg ms | P95 ms |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for sc in perf.get("scenarios", []):
            sl = sc["latency"]
            lines.append(
                f"| `{sc['scenario']}` | {sc['concurrency']} | {sc['successful_requests']}/{sc['total_requests']} | {sc['timeout_count']} | {sc['throughput_rps']} | {sl['avg_ms']} | {sl['p95_ms']} |"
            )
    else:
        lines.append("- Not executed in this run.")

    lines += [
        "",
        "## 9. Limitations & Next Steps",
        "",
    ]
    if dc["intents_blocked_missing_llm_key"] > 0:
        lines.append(
            f"- {dc['intents_blocked_missing_llm_key']} LLM-dependent official intent(s) remain blocked until a live `GENIE_LLM_API_KEY` is configured."
        )
    else:
        lines.append(
            "- All 40 official intents executed against the live LLM provider (`"
            + str(metadata["llm_model"])
            + "`); estimated USD cost reflects published list-rate pricing (free-tier usage may bill $0.00 up to tier limits)."
        )
        lines.append(
            "- Historical baselines are preserved under `evaluations/results/history/` (`pre_groq_baseline/` and `groq_run_1_baseline/`)."
        )
    lines.append("- Never treat `BLOCKED` intents as `PASS`.")
    return "\n".join(lines) + "\n"


def main() -> int:
    cfg = load_eval_config()
    report_path = cfg.results_dir / "report.json"
    if not report_path.exists():
        print("No report.json found. Run `python -m evaluations.run_eval` first.", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    meta = data.get("metadata", {})
    eval_only = {k: v for k, v in data.items() if k != "metadata"}
    out = write_eval_reports(
        cfg,
        eval_only,
        started_at=meta.get("started_at", ""),
        completed_at=meta.get("completed_at", ""),
    )
    print(f"Regenerated reports in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
