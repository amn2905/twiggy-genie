# Phase G5 — Production Infrastructure Report

Detailed matrices: [`docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`](../../../docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md) and [`qa/results/g4_3/production_infrastructure_readiness.md`](../g4_3/production_infrastructure_readiness.md). **No services purchased or provisioned.**

## 1. Recommended Cost-Conscious Production Architecture (`[APPROVAL REQUIRED]`)

| Layer | Recommended Option | Rationale / Key Requirement |
| --- | --- | --- |
| **Frontend SPA (`web`)** | Static HTTPS CDN (e.g., Vercel) *or* unprivileged Nginx container (`1.28.3-r12`, UID `101`) | CDN removes edge Nginx patching burden; container mode preserves same-origin unbuffered `/api/` & `/api/genie/` SSE proxy (`proxy_read_timeout 360s`) |
| **Backend Services (`3`×)** | Render / Railway / Fly.io managed HTTPS containers (1 service each: `commerce-api`, `mcp-server`, `genie-agent`) | Independent scaling, managed TLS 1.2+/1.3 + HSTS, private networking for `commerce-api` `/internal/*` and `mcp-server` if internal-only |
| **PostgreSQL `18.6`** | Neon (or RDS) managed Postgres with `?sslmode=require` & PITR | `normalize_database_url()` already supports Neon/RDS TLS URLs; hosts both `public` and `genie` schemas |
| **Redis `7+`** | Managed TLS Redis (`rediss://`, Upstash/Redis Cloud/ElastiCache) | Shared across **all** replicas for rate limiting, Pub/Sub SSE wakeup & ZSET SSE leases |
| **LLM Provider** | Paid Gemini Flash-Lite tier (existing `openai_compatible` config) *or* Groq paid tier | Eliminates free-tier HTTP `429`; keep API key strictly server-side in platform secret manager |
| **Observability & Secrets** | Platform secret manager + managed log drain + uptime/5xx/429 alerts | Zero secrets in images/bundles/Git; `request_id` JSON logging already scrubs tokens |

*Estimated operational cost:* **`[VERIFY AT SIGN-UP / APPROVAL REQUIRED]`** (not fabricated; depends on chosen tier, region, Postgres storage, Redis memory, and LLM token volume).

## 2. Exact `.env.example` Variable Catalog (Names Only — Zero Secret Values)

- **Shared / Runtime:** `APP_ENV` (`production`), `LOG_LEVEL` (`INFO`), `REDIS_URL` (`rediss://...`), `DEFAULT_TIMEZONE` (`Asia/Kolkata`)
- **Commerce API:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DATABASE_URL`, `COMMERCE_API_HOST`, `COMMERCE_API_PORT`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `MCP_TOKEN_DEFAULT_EXPIRE_DAYS`, `EVAL_TOKEN_EXPIRE_HOURS`, `INTERNAL_SERVICE_SECRET`, `CONFIRMATION_TTL_MINUTES`, `HIGH_VALUE_ORDER_THRESHOLD_INR`, `BASE_DELIVERY_FEE_INR`, `SERVICE_FEE_INR`, `ETA_AVG_SPEED_KMH`, `ETA_FALLBACK_TRAVEL_MINUTES`, `ORDER_SIM_ENABLED` (**`false`**), `ORDER_SIM_POLL_SECONDS`, `ORDER_SIM_*_SECONDS` (4 transition vars), `CORS_ORIGINS` (`https://...`), `DATASET_PATH`, `RATE_LIMIT_ENABLED` (`true`), `MAX_REQUEST_BODY_BYTES`, `COOKIE_AUTH_ENABLED` (`true`), `COOKIE_SECURE` (`true`), `COOKIE_SAMESITE` (`lax`), `WEATHER_ENABLED` (**`false`** unless licensed), `WEATHER_LICENSE_ACKNOWLEDGED`, `OPEN_METEO_API_KEY`
- **MCP Server:** `MCP_SERVER_HOST`, `MCP_SERVER_PORT`, `COMMERCE_API_BASE_URL`, `MCP_REQUEST_TIMEOUT_SECONDS`, `MCP_CORS_ORIGINS` (`https://...`), `MCP_ALLOWED_HOSTS` (exact prod hostname), `MCP_ENABLE_DNS_REBINDING_PROTECTION` (`true`)
- **Genie Agent:** `GENIE_AGENT_HOST`, `GENIE_AGENT_PORT`, `MCP_SERVER_URL`, `GENIE_DB_SCHEMA` (`genie`), `GENIE_DATABASE_URL`, `GENIE_ENCRYPTION_KEY` (valid Fernet key), `GENIE_MCP_TOKEN_TTL_MINUTES`, `GENIE_LLM_PROVIDER`, `GENIE_LLM_BASE_URL`, `GENIE_LLM_API_KEY`, `GENIE_LLM_MODEL`, `GENIE_LLM_TEMPERATURE`, `GENIE_LLM_MAX_TOKENS`, `GENIE_LLM_TIMEOUT`, `GENIE_STT_API_KEY` (blank = disabled), `GENIE_STT_BASE_URL`, `GENIE_STT_MODEL`, `GENIE_STT_TIMEOUT`, `GENIE_CORS_ORIGINS` (`https://...`)
- **Frontend build-time:** `WEB_PORT`, `VITE_COMMERCE_API_URL`, `VITE_GENIE_AGENT_URL`, `VITE_STT_ENDPOINT`

## 3. Verified Validator Gaps to Address Before Public Prod (Non-Blocking for Prep)

`commerce-api` `validate_production_safety()` enforces `ORDER_SIM_ENABLED=false`, `COOKIE_SECURE=true`, `REDIS_URL`, and secret length/placeholders, **but** does not yet reject `WEATHER_ENABLED=true` without `WEATHER_LICENSE_ACKNOWLEDGED=true`, `LOG_LEVEL=DEBUG`, localhost `DATABASE_URL`, or `http://` `CORS_ORIGINS` (unlike `mcp-server`/`genie-agent`). Set those explicitly in production env and harden the validator in an approved change.
