# Twiggy Genie — Performance & Load Report (Local QA)

- **Environment:** Local Docker Compose (`twiggy-genie-qa`, PostgreSQL `18.6`, Redis `7-alpine`, single container per service, `120` restaurants / `3,000` dishes).
- **Important Caveat:** Measurements reflect **local Docker loopback** and are **NOT guaranteed production capacity**.
- **Raw Data:** [qa/results/performance_results.json](results/performance_results.json)

## 1. Backend Endpoint Concurrency (`1 / 5 / 10 / 25` Users, Pre-Redis Baseline)

Every scenario recorded **`0` errors and `0` timeouts**.

| Scenario | c=1 Avg / P95 (ms) | c=5 Avg / P95 (ms) | c=10 Avg / P95 (ms) | c=25 Avg / P95 (ms) | c=25 RPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| `restaurant_search` | 17.37 / 19.91 | 42.24 / 52.25 | 67.38 / 81.02 | 144.29 / 195.01 | 146.47 |
| `menu_retrieval` | 9.90 / 10.24 | 28.77 / 44.96 | 50.19 / 66.61 | 112.87 / 162.28 | 182.36 |
| `auth_me` | 13.70 / 14.81 | 42.55 / 48.28 | 49.57 / 63.50 | 106.44 / 145.41 | 194.52 |
| `cart_get` | 11.92 / 12.30 | 28.12 / 35.37 | 66.23 / 75.92 | 132.68 / 162.89 | 154.40 |
| `suggestions_cached` | 20.76 / 23.47 | 62.05 / 81.76 | 164.38 / 207.13 | 353.68 / 494.99 | 59.15 |

*(P90, P99, median, min, and max for all 20 rows are stored in `qa/results/performance_results.json`.)*

## 2. Live LLM Latency & Token Consumption (Groq Free Tier)

- **Model:** `openai_compatible` / `openai/gpt-oss-120b`
- **Post-hardening live smoke (intent `1`, `2` MCP tool calls):** `5,341.82 ms`, `15,512` input tokens, `2,290` output tokens (`PASS`).
- **Live Hinglish probe (`2` MCP tool calls):** `4,296.27 ms`, `15,486` input tokens, `2,260` output tokens.
- **Rate-limit constraint:** Groq free tier (`8,000 TPM` / `100 RPD`) limits multi-turn throughput; production traffic requires a higher-tier provider plan and further prompt/menu trimming.

## 3. Frontend Bundle Optimization (Post-Hardening)

Route-level `React.lazy()` + `<Suspense>` splitting reduced the initial bundle cleanly (`0` CSS warnings, `0` chunk-size warnings):

| Asset | Size (`KiB`) |
| --- | ---: |
| `index-BB6d_Xt0.js` *(initial entry — down from ~`962 kB`)* | `342.10` |
| `GeniePage-rjaQy0_M.js` *(lazy)* | `183.73` |
| `LandingPage-CSUzcPpa.js` *(lazy)* | `132.16` |
| `schemas-CZ2cW4uQ.js` *(lazy)* | `121.63` |
| `dialog-CU02JVLW.js` *(lazy)* | `46.74` |
| `index-xf6ts2Kt.css` | `29.43` |
| `GroupRoomPage-H1ld1zha.js` *(lazy)* | `14.50` |

## 4. Container Resource Snapshot (`docker stats --no-stream`, Post-Hardening)

| Container | Memory Usage | Notes |
| --- | ---: | --- |
| `twiggy-qa-redis` | `7.14 MiB` | Distributed rate limiter (`redis:7-alpine`) |
| `twiggy-qa-web` | `15.74 MiB` | Nginx static SPA + CSP |
| `twiggy-qa-mcp-server` | `49.38 MiB` | Stateless Streamable HTTP |
| `twiggy-qa-postgres` | `60.27 MiB` | PostgreSQL `18.6` |
| `twiggy-qa-commerce-api` | `84.89 MiB` | FastAPI + SQLAlchemy pool |
| `twiggy-qa-genie-agent` | `84.98 MiB` | FastAPI + MCP client + Fernet |

## 5. Remaining Optimization Opportunities

- `suggestions_cached` loads all open restaurants + dishes in Python per request (`353.68 ms` avg at `c=25`); SQL-level filtering or short Redis memoization will improve scalability for larger catalogs.
