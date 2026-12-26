# Twiggy Genie — Performance & Load Report (Local QA)

- **Environment:** Local Docker Compose (`twiggy-genie-qa`, PostgreSQL `18.6`, single container per service, `120` restaurants / `3,000` dishes).
- **Important Caveat:** Measurements reflect **local Docker loopback** and are **NOT guaranteed production capacity**.
- **Raw Data:** [qa/results/performance_results.json](results/performance_results.json)

## 1. Backend Endpoint Concurrency (`1 / 5 / 10 / 25` Users)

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
- **Live Hinglish probe (`2` MCP tool calls):** `latency_ms = 4,296.27 ms`, `15,486` input tokens, `2,260` output tokens.
- **Rate-limit incident (QA runner 3-tool turn):** `13,890` input + `1,080` output tokens hit Groq `429` (`retry_after_seconds: 23.0 > max_retry_wait_seconds: 15.0`); fail-fast handler stopped safely without retrying transactions.
- **Note:** Groq free-tier (`8,000 TPM` / `100 RPD`) limits multi-turn agent throughput; production traffic requires a higher-tier provider plan and response caching/prompt trimming.

## 3. Container Resource Snapshot (`docker stats --no-stream`)

| Container | Memory Usage | Notes |
| --- | ---: | --- |
| `twiggy-qa-web` | `15.14 MiB` | Nginx static SPA |
| `twiggy-qa-mcp-server` | `46.93 MiB` | Stateless Streamable HTTP |
| `twiggy-qa-commerce-api` | `90.95 MiB` | FastAPI + SQLAlchemy pool |
| `twiggy-qa-postgres` | `91.42 MiB` | PostgreSQL `18.6` |
| `twiggy-qa-genie-agent` | `94.93 MiB` | FastAPI + MCP client + Fernet |

## 4. Optimization Opportunities

- `suggestions_cached` loads all open restaurants + dishes in Python per request (`353.68 ms` avg at `c=25`); SQL-level filtering or short memoization will improve scalability for larger catalogs.
- Frontend JS bundle is a single `933.66 kB` chunk (`279.52 kB` gzip); add route-level `React.lazy()` code splitting.
