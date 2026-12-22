"""CLI entrypoint: python -m evaluations.run_perf."""

from __future__ import annotations

import json

from evaluations.config import load_eval_config
from evaluations.runners.perf_runner import run_performance_suite


def main() -> int:
    cfg = load_eval_config()
    res = run_performance_suite(cfg)
    cfg.results_dir.mkdir(parents=True, exist_ok=True)
    out = cfg.results_dir / "performance_report.json"
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"Performance suite completed -> {out}")
    for sc in res["scenarios"]:
        print(
            f"  {sc['scenario']}: {sc['successful_requests']}/{sc['total_requests']} OK, "
            f"rps={sc['throughput_rps']}, avg={sc['latency']['avg_ms']}ms, p95={sc['latency']['p95_ms']}ms"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
