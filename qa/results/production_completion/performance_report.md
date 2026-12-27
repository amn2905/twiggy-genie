# Local Performance & Load Test Report (Closure Remediation)

- **Audit date:** `2026-12-27`
- **Base commit:** `d9db22f` (with uncommitted Priority 1 closure fixes)
- **Raw artifact:** [perf_results.json](perf_results.json)
- **Configuration guide:** [PERFORMANCE_CONFIGURATION_GUIDE.md](PERFORMANCE_CONFIGURATION_GUIDE.md)
- **Status:** **PASS** *(root cause eliminated; `0` timeouts & `0` errors across `1–50` concurrent users with Redis rate limiting enabled).*

## 1. Root Cause Identified (`d9db22f`)

During the clean isolated `50`-concurrent-user burst (`task-4022`), `commerce-api` collapsed to `6.35 rps` (`p50=15000.97ms`, `100×200`, `100×timeout`, `10` errors). Container logs pinpointed the exact stack trace (`07:46:57.772`):

- `order_simulator.run_simulator_loop()` invoked synchronous SQLAlchemy `advance_due_orders()` directly on the asyncio event-loop thread.
- When all `15` pooled DB connections (`DB_POOL_SIZE=5, DB_MAX_OVERFLOW=10`) were briefly busy, the simulator blocked in `QueuePool._do_get(timeout=30.00)` **on the event-loop thread**, freezing coroutine cleanup (`finally: session.close()`) for `30s`.
- Synchronous `redis-py` `eval(...)` calls also ran inside async middleware/routes across `commerce-api`, `mcp-server`, and `genie-agent` (inside `self._lock`), and group-order SSE held its dependency session open without closing it before polling.

## 2. Before vs After Benchmarks (QA Stack, `RATE_LIMIT_ENABLED=true`, `ORDER_SIM_ENABLED=true`)

| Workload (`n`, conc) | Baseline `d9db22f` (1 worker) | After Fix (1 worker, `5+10`) | After Fix (2 workers, `10+10`) |
| --- | ---: | ---: | ---: |
| `restaurants_c1` (`20`, `c=1`) | `31.07 rps` / `p50 26.98ms` / `0` TO | **`72.46 rps`** / `p50 7.08ms` / `0` TO | `65.50 rps` / `p50 7.46ms` / `0` TO |
| `restaurants_c5` (`20`, `c=5`) | `77.40 rps` / `p50 63.46ms` / `0` TO | **`156.44 rps`** / `p50 26.94ms` / `0` TO | **`262.71 rps`** / `p50 15.75ms` / `0` TO |
| `restaurants_c10` (`40`, `c=10`) | `77.84 rps` / `p50 117.02ms` / `0` TO | **`156.12 rps`** / `p50 60.42ms` / `0` TO | **`176.91 rps`** / `p50 51.72ms` / `0` TO |
| `restaurants_c25` (`100`, `c=25`) | `90.08 rps` / `p50 255.46ms` / `0` TO | **`150.73 rps`** / `p50 157.40ms` / `0` TO | **`223.91 rps`** / `p50 106.20ms` / `0` TO |
| **`restaurants_c50` (`200`, `c=50`)** | **`6.35 rps` / `p50 15000.97ms` / `100` TO / `10` ERR** | **`156.17 rps` / `p50 300.72ms` / `p95 485.98ms` / `0` TO / `0` ERR** | **`221.63 rps` / `p50 208.40ms` / `p95 267.11ms` / `0` TO / `0` ERR** |
| `menu_api_c50` (`200`, `c=50`) | — | — | **`253.14 rps` / `p50 184.17ms` / `p95 237.90ms` / `0` TO / `0` ERR** |
| `health_direct_c15` (`60`, `c=15`) | `253.12 rps` / `p50 40.93ms` | **`678.44 rps`** / `p50 20.25ms` | — |
| `healthz_nginx_c15` (`60`, `c=15`) | `1016.66 rps` / `p50 9.87ms` | **`2197.39 rps`** / `p50 5.31ms` | — |
| `POST /api/auth/login` Redis RL | `15×401, 5×429` | **`15×401, 5×429`** (`0` TO) | — |
| `PG_CONNS` / `REDIS_FALLBACKS` / `ERRORS` | `14\|100` / `0` / `10` | **`14\|100` / `0` / `0`** | **`29\|100` / `0` / `0`** |
| SSE Pub/Sub wakeup (`G3-12`) | — | **`6.06 ms`** (`cap=10 → 429 → 200`) | — |

Final post-shield sanity check on `qa-commerce-api` (`sha256:fbd44735...`, 1 worker): `restaurants_c50` → **`149.81 rps`**, `p50=299.44ms`, `p95=418.42ms`, `p99=620.66ms`, `200×200` (`0` timeouts, `0` `5xx`).
