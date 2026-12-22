"""Performance & reliability runner against the isolated evaluation stack."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import httpx

from evaluations.config import EvalConfig
from evaluations.evaluators.latency import summarize_latencies
from evaluations.fixtures.users import create_isolated_eval_user
from evaluations.runners.intent_runner import _cleanup_eval_user


def run_performance_suite(config: EvalConfig) -> dict[str, Any]:
    users = [
        create_isolated_eval_user(
            config.commerce_api_url, tag=f"perf-{i}", diet="veg", allergens=[], city="Bengaluru", budget=600
        )
        for i in range(4)
    ]
    try:
        def _timed_get(url: str, token: str) -> tuple[bool, float, str | None]:
            t0 = time.perf_counter()
            try:
                with httpx.Client(timeout=10.0) as c:
                    r = c.get(url, headers={"Authorization": f"Bearer {token}"})
                    ms = (time.perf_counter() - t0) * 1000
                    return r.status_code == 200, ms, None if r.status_code == 200 else f"HTTP_{r.status_code}"
            except httpx.TimeoutException:
                return False, (time.perf_counter() - t0) * 1000, "TIMEOUT"
            except Exception as exc:
                return False, (time.perf_counter() - t0) * 1000, type(exc).__name__

        # 1. Concurrent read-only restaurant searches (20 requests, 8 workers)
        t_start = time.perf_counter()
        search_results = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = [
                pool.submit(_timed_get, f"{config.commerce_api_url}/api/restaurants?city=Bengaluru&is_open=true", users[i % 4].jwt_token)
                for i in range(20)
            ]
            for f in as_completed(futs):
                search_results.append(f.result())
        search_wall_s = max(time.perf_counter() - t_start, 0.001)

        # 2. Concurrent menu fetches (20 requests, 8 workers)
        t_start = time.perf_counter()
        menu_results = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = [
                pool.submit(_timed_get, f"{config.commerce_api_url}/api/restaurants/R001/menu", users[i % 4].jwt_token)
                for i in range(20)
            ]
            for f in as_completed(futs):
                menu_results.append(f.result())
        menu_wall_s = max(time.perf_counter() - t_start, 0.001)

        # 3. Concurrent authenticated Genie deterministic requests (4 users × 1)
        def _timed_genie(u) -> tuple[bool, float, str | None]:
            t0 = time.perf_counter()
            try:
                with httpx.Client(timeout=15.0) as c:
                    r = c.post(
                        f"{config.genie_agent_url}/api/genie/chat/stream",
                        headers={"Authorization": f"Bearer {u.jwt_token}"},
                        json={"message": "make it two"},
                    )
                    ms = (time.perf_counter() - t0) * 1000
                    return r.status_code == 200, ms, None if r.status_code == 200 else f"HTTP_{r.status_code}"
            except httpx.TimeoutException:
                return False, (time.perf_counter() - t0) * 1000, "TIMEOUT"
            except Exception as exc:
                return False, (time.perf_counter() - t0) * 1000, type(exc).__name__

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            genie_results = list(pool.map(_timed_genie, users))
        genie_wall_s = max(time.perf_counter() - t_start, 0.001)

        def _summarize(name: str, rows: list[tuple[bool, float, str | None]], wall_s: float, conc: int) -> dict[str, Any]:
            ok = sum(1 for s, _, _ in rows if s)
            errs = [e for s, _, e in rows if not s and e]
            return {
                "scenario": name,
                "concurrency": conc,
                "total_requests": len(rows),
                "successful_requests": ok,
                "failed_requests": len(rows) - ok,
                "timeout_count": errs.count("TIMEOUT"),
                "error_categories": errs,
                "throughput_rps": round(len(rows) / wall_s, 2),
                "latency": summarize_latencies([ms for _, ms, _ in rows]),
            }

        return {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scenarios": [
                _summarize("concurrent_restaurant_search", search_results, search_wall_s, 8),
                _summarize("concurrent_menu_retrieval", menu_results, menu_wall_s, 8),
                _summarize("concurrent_genie_deterministic_turns", genie_results, genie_wall_s, 4),
            ],
        }
    finally:
        for u in users:
            _cleanup_eval_user(config.eval_db_url, u.user_id)
