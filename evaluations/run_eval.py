"""CLI entrypoint: python -m evaluations.run_eval."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from evaluations.config import load_eval_config
from evaluations.reports.generate import write_eval_reports
from evaluations.runners.intent_runner import run_official_evaluation


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie official intent evaluation.")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit of intents to evaluate.")
    parser.add_argument("--start-id", type=int, default=1, help="First intent ID to evaluate.")
    parser.add_argument("--end-id", type=int, default=40, help="Last intent ID to evaluate.")
    parser.add_argument("--sleep-seconds", type=float, default=0.0, help="Delay between LLM intents for rate limiting.")
    parser.add_argument("--retries", type=int, default=1, help="Retries on HTTP 429 rate limits.")
    parser.add_argument("--retry-wait", type=float, default=65.0, help="Seconds to wait before retrying on HTTP 429.")
    parser.add_argument("--resume", action="store_true", help="Resume from existing checkpoint file.")
    args = parser.parse_args()

    cfg = load_eval_config()
    cfg.results_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = cfg.results_dir / ".eval_checkpoint.json"
    resume_map = {}
    if args.resume and ckpt_path.exists():
        raw = json.loads(ckpt_path.read_text(encoding="utf-8"))
        resume_map = {int(k): v for k, v in raw.items()}

    def _save_ckpt(data: dict) -> None:
        ckpt_path.write_text(json.dumps({str(k): v for k, v in data.items()}, indent=2), encoding="utf-8")

    started = datetime.now(timezone.utc).isoformat()
    result = run_official_evaluation(
        cfg,
        limit=args.limit,
        start_id=args.start_id,
        end_id=args.end_id,
        sleep_seconds=args.sleep_seconds,
        rate_limit_retries=args.retries,
        retry_wait_seconds=args.retry_wait,
        resume_from=resume_map or None,
        checkpoint_cb=_save_ckpt,
    )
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
