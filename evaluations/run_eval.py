"""CLI entrypoint: python -m evaluations.run_eval."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from evaluations.config import load_eval_config
from evaluations.reports.generate import write_eval_reports
from evaluations.runners.intent_runner import run_official_evaluation


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie official intent evaluation.")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit of intents to evaluate.")
    args = parser.parse_args()

    cfg = load_eval_config()
    started = datetime.now(timezone.utc).isoformat()
    result = run_official_evaluation(cfg, limit=args.limit)
    completed = datetime.now(timezone.utc).isoformat()
    out_dir = write_eval_reports(cfg, result, started_at=started, completed_at=completed)

    ts = result["task_success"]
    print(
        f"Eval completed: {ts['successful']} PASS, {ts['failed']} FAIL, "
        f"{ts['partial']} PARTIAL, {ts['blocked']} BLOCKED (total {ts['total_intents']})."
    )
    print(f"Reports written to: {out_dir}")
    return 0 if ts["failed"] == 0 and result["constraint_violations"]["dietary_violations_committed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
