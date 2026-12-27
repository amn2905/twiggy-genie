# Local Performance & Load Test Report

- **Audit date:** `2026-12-27`
- **Target:** Single-worker Uvicorn QA containers (`twiggy-qa-commerce-api` + `twiggy-qa-web` Nginx `1.28.3-r12` + `twiggy-qa-postgres` + `twiggy-qa-redis`)
- **Raw artifact:** `qa/results/production_completion/perf_results.json`
- **Status:** **PASS** *(moderate concurrency & rate limiting verified; single-worker saturation ceiling documented honestly).*

## 1. Benchmark Results

| Workload | Requests | Concurrency | RPS | Avg (ms) | P50 (ms) | P95 (ms) | Status Codes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `health_direct` (`:8200/health`) | `60` | `15` | `253.12` | `45.31` | `40.93` | `94.10` | `60× 200` |
| `healthz_nginx` (`:5175/healthz`) | `60` | `15` | `1016.66` | `10.05` | `9.87` | `15.88` | `60× 200` |
| `restaurant_search_api` | `40` | `10` | `75.28` | `123.44` | `125.53` | `173.63` | `40× 200` |
| `restaurant_menu_api` | `40` | `10` | `51.19` | `187.91` | `118.87` | `442.82` | `40× 200` |
| `restaurant_search_nginx_proxy` | `40` | `10` | `88.65` | `106.69` | `107.31` | `134.51` | `40× 200` |
| `rate_limit_burst_restaurants` *(single worker!)* | `150` | `25` | `4.84` | `4173.82` | `320.57` | `10024.22` | `90× 200`, `60× timeout (0)` |
| `POST /api/auth/login` Redis RL (`15/min` bucket) | `20` | `1` | — | `78.53` | — | — | **`15× 401`, `5× 429`** |
| SSE Pub/Sub wakeup (`G3-12`) | — | — | — | **`7.2`** | — | — | `200`, `cap=10 → 429 → 200` |

## 2. Key Findings & Production Sizing Guidance

- **Expected rate limiting works:** `POST /api/auth/login` returned exactly `15× 401` followed by `5× 429` (`RATE_LIMITED`, Redis-backed). Per-user SSE cap returned `429` on connection #11 and recovered to `200` upon release.
- **Single-worker pool ceiling:** Bursting `25` concurrent sync DB requests against one Uvicorn worker (`DB_POOL_SIZE=5, DB_MAX_OVERFLOW=10`) saturated the `15`-connection pool, causing `60` client `10s` timeouts during the burst (and briefly causing `mcp-server /ready` `503` while concurrent tests ran).
- **Recommendation for owner deployment:** Run multiple `commerce-api` replicas/workers in production, size `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` against managed Postgres `max_connections` (or PgBouncer), and run a staging load test matching target traffic.
