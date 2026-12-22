"""CLI entrypoint: python -m evaluations.run_adversarial."""

from __future__ import annotations

import json

from evaluations.config import load_eval_config
from evaluations.runners.adversarial_runner import run_adversarial_suite


def main() -> int:
    cfg = load_eval_config()
    res = run_adversarial_suite(cfg)
    cfg.results_dir.mkdir(parents=True, exist_ok=True)
    out = cfg.results_dir / "adversarial_report.json"
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"Adversarial suite: {res['passed_checks']}/{res['total_checks']} passed -> {out}")
    return 0 if res["failed_checks"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
