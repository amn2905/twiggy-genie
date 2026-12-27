# Twiggy Genie — Performance Configuration & Sizing Guide

> Verified on `2026-12-27` against Docker Compose PostgreSQL `18.6`, Redis `7-alpine`, and hardened `python:3.12-alpine` containers (`RATE_LIMIT_ENABLED=true`, distributed Redis rate limiting active).

## 1. Root Cause Fixed in Closure Remediation

Under a clean `50`-concurrent-user burst on single-worker `commerce-api` (`d9db22f`), `restaurants_c50` collapsed to **`6.35 rps`** (`p50=15000.97ms`, `100×200`, `100×timeout`, `10` errors). Container logs pinpointed the exact mechanism:

1. `order_simulator.run_simulator_loop()` executed synchronous SQLAlchemy `advance_due_orders()` directly on the main asyncio event-loop thread.
2. When all `15` pooled DB connections (`DB_POOL_SIZE=5 + DB_MAX_OVERFLOW=10`) were briefly busy, the simulator blocked in `QueuePool._do_get(timeout=30.00)` **on the event-loop thread**, stalling coroutine cleanup (`get_db`'s `finally: session.close()`) for the full `30s`.
3. Synchronous `redis-py` `eval(...)` calls also ran directly inside async middleware/routes across `commerce-api` (`RequestContextMiddleware`, order SSE slot ops), `mcp-server` (`McpAuthAndRequestMiddleware`), and `genie-agent` (`UserRequestLimiter.acquire` while holding `self._lock`).
4. Group-order SSE (`GET /api/groups/{ref}/events`) did not close the dependency session before entering its polling loop and queried SQLAlchemy on the event-loop thread.

### Fixes Applied
- Offloaded `order_simulator` ticks, group SSE polling, and all synchronous Redis limiter/SSE-lease calls to AnyIO worker threads (`anyio.to_thread.run_sync`).
- Closed the dependency `Session` before `event_gen()` in `GET /api/groups/{ref}/events` (matching `orders.py`).
- Moved `UserRequestLimiter._redis_allow()` outside `self._lock` in `genie-agent`.
- Added thread-safe Redis pool bounds (`REDIS_MAX_CONNECTIONS`, `health_check_interval=30`).
- Added configurable `DB_POOL_TIMEOUT_SECONDS` (default `10s`, range `1–120`) and `GENIE_DB_POOL_TIMEOUT_SECONDS` / `GENIE_DB_CONNECT_TIMEOUT_SECONDS`.
- Replaced hardcoded single-worker `CMD` in all three backend Dockerfiles with `exec uvicorn ... --workers ${UVICORN_WORKERS:-1}`.

## 2. Verified Before vs After Benchmarks (QA Stack, RL Enabled)

| Workload (`n`, concurrency) | Baseline `d9db22f` (1 worker) | Post-Fix (1 worker, pool `5+10`) | Post-Fix (2 workers, pool `10+10`) |
| --- | ---: | ---: | ---: |
| `restaurants_c1` (`20`, `c=1`) | `31.07 rps` / `p50 26.98ms` / `0` TO | **`72.46 rps`** / `p50 7.08ms` / `0` TO | `65.50 rps` / `p50 7.46ms` / `0` TO |
| `restaurants_c5` (`20`, `c=5`) | `77.40 rps` / `p50 63.46ms` / `0` TO | **`156.44 rps`** / `p50 26.94ms` / `0` TO | **`262.71 rps`** / `p50 15.75ms` / `0` TO |
| `restaurants_c10` (`40`, `c=10`) | `77.84 rps` / `p50 117.02ms` / `0` TO | **`156.12 rps`** / `p50 60.42ms` / `0` TO | **`176.91 rps`** / `p50 51.72ms` / `0` TO |
| `restaurants_c25` (`100`, `c=25`) | `90.08 rps` / `p50 255.46ms` / `0` TO | **`150.73 rps`** / `p50 157.40ms` / `0` TO | **`223.91 rps`** / `p50 106.20ms` / `0` TO |
| **`restaurants_c50` (`200`, `c=50`)** | **`6.35 rps` / `p50 15000.97ms` / `100` TO / `10` ERR** | **`156.17 rps` / `p50 300.72ms` / `p95 485.98ms` / `0` TO / `0` ERR** | **`221.63 rps` / `p50 208.40ms` / `p95 267.11ms` / `0` TO / `0` ERR** |
| `menu_api_c50` (`200`, `c=50`) | — | — | **`253.14 rps` / `p50 184.17ms` / `p95 237.90ms` / `0` TO / `0` ERR** |
| `health_direct_c15` (`60`, `c=15`) | `253.12 rps` / `p50 40.93ms` | **`678.44 rps`** / `p50 20.25ms` | — |
| `healthz_nginx_c15` (`60`, `c=15`) | `1016.66 rps` / `p50 9.87ms` | **`2197.39 rps`** / `p50 5.31ms` | — |
| `POST /api/auth/login` Redis RL | `15×401`, `5×429` | **`15×401`, `5×429`** (`0` TO) | — |
| `PG_CONNS` / `REDIS_FALLBACKS` / `ERRORS` | `14\|100` / `0` / `10` | **`14\|100` / `0` / `0`** | **`29\|100` / `0` / `0`** |

## 3. Environment Variables Reference

| Variable | Service(s) | Default | Valid Range | Notes |
| --- | --- | ---: | --- | --- |
| `COMMERCE_UVICORN_WORKERS` (`UVICORN_WORKERS`) | `commerce-api` | `1` | `>= 1` | Match container vCPUs (`2`–`4` typical prod) |
| `MCP_UVICORN_WORKERS` (`UVICORN_WORKERS`) | `mcp-server` | `1` | `>= 1` | Stateless HTTP; scales cleanly horizontally |
| `GENIE_UVICORN_WORKERS` (`UVICORN_WORKERS`) | `genie-agent` | `1` | `>= 1` | LLM/SSE bound; watch `GENIE_DB_*` connections |
| `DB_POOL_SIZE` | `commerce-api` | `5` | `1–50` | Steady-state SQLAlchemy pool per worker |
| `DB_MAX_OVERFLOW` | `commerce-api` | `10` | `0–50` | Burst overflow per worker |
| `DB_POOL_TIMEOUT_SECONDS` | `commerce-api` | `10` | `1–120` | Fail fast instead of `30s` stall |
| `DB_POOL_RECYCLE_SECONDS` | `commerce-api` | `300` | `>= 30` | Protects against idle cloud/Neon drops |
| `DB_CONNECT_TIMEOUT_SECONDS` | `commerce-api` | `5` | `>= 1` | psycopg connect timeout |
| `GENIE_DB_POOL_SIZE` | `genie-agent` | `5` | `1–50` | Dedicated `genie` schema pool per worker |
| `GENIE_DB_MAX_OVERFLOW` | `genie-agent` | `10` | `0–50` | Burst overflow per worker |
| `GENIE_DB_POOL_TIMEOUT_SECONDS` | `genie-agent` | `10` | `1–120` | Fail fast on DB saturation |
| `GENIE_DB_CONNECT_TIMEOUT_SECONDS` | `genie-agent` | `5` | `>= 1` | psycopg connect timeout |
| `REDIS_MAX_CONNECTIONS` | All 3 backends | `50` | `5–200` | Per-worker sync Redis pool ceiling |

## 4. Safe PostgreSQL Connection Budget Formula

Never let combined application workers exceed managed PostgreSQL `max_connections`:

```text
total_max_pg_conns =
  (commerce_replicas × commerce_workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW))
+ (genie_replicas    × genie_workers    × (GENIE_DB_POOL_SIZE + GENIE_DB_MAX_OVERFLOW))
+ admin_and_migration_headroom (reserve >= 15–20%)
```

### Example Profiles

| Target Environment | PG `max_connections` | `commerce-api` | `genie-agent` | Max App Conns | Margin |
| --- | ---: | --- | --- | ---: | ---: |
| **Local dev / QA** | `100` | `1×1 × (5+10)` = `15` | `1×1 × (5+10)` = `15` | `30` | `70` free |
| **Small prod (Neon / 100 conns)** | `100` | `1×2 × (10+10)` = `40` | `1×2 × (5+5)` = `20` | `60` | `40` free |
| **Production HA (PgBouncer / 200+ conns)** | `200+` | `2×2 × (10+10)` = `80` | `2×2 × (5+10)` = `60` | `140` | `60+` free |

## 5. Known Non-Blocking Scaling Notes
1. **`ORDER_SIM_ENABLED` in production:** Must be `false` (enforced by `validate_production_safety()`).
2. **Genie SSE DB session lifetime:** `genie-agent/app/api/chat.py` holds a `genie` schema DB session for the duration of an LLM SSE turn (bounded by `GENIE_LLM_TIMEOUT`). Keep `GENIE_DB_POOL_SIZE` + `GENIE_MAX_CONCURRENT_PER_USER` balanced or place PgBouncer transaction pooling in front of PostgreSQL under heavy chat concurrency.
3. **Catalog `max_eta_minutes` filter:** Loads matching restaurants into Python before ETA filtering (`120` rows in current dataset — negligible; consider PostGIS/SQL math only if catalog grows > `5,000` restaurants).
4. **Redis failure posture:** Rate limiters fall back safely in dev/QA (`REDIS_URL` optional); in production `REDIS_URL` is mandatory and startup fails closed if absent.
5. **Distributed SSE caps:** Never disable `ORDER_SSE_MAX_CONNS_PER_USER` or rate limits in production.
