# Twiggy Genie — G4.2 Production Deployment Plan

> **Status:** Planning document only. **No public deployment has been executed.**  
> Items marked **[APPROVAL REQUIRED]** represent decisions not yet confirmed by the project owner. No hosting providers, domains, credentials, service limits, or costs are invented here.

## 1. Target Topology & Infrastructure Decisions

| Component | Repository Service | Architectural Requirement | Decision Status |
| --- | --- | --- | --- |
| **Frontend SPA** | `web/` (`nginxinc/nginx-unprivileged:1.28-alpine`, port `8080`, UID `101`) | Static HTTPS SPA hosting or container edge with CSP, HSTS, and SSE-compatible proxy (`proxy_buffering off`) | **[APPROVAL REQUIRED]** Choose static host (e.g., Vercel) vs container host |
| **Commerce API** | `commerce-api/` (`python:3.12-alpine`, port `8000`, UID `101`) | Private/edge HTTPS FastAPI service, `APP_ENV=production`, `ORDER_SIM_ENABLED=false` | **[APPROVAL REQUIRED]** Choose container host, region & replica count |
| **MCP Server** | `mcp-server/` (`python:3.12-alpine`, port `8001`, UID `101`) | Remote HTTPS Streamable HTTP `/mcp` with pinned `MCP_ALLOWED_HOSTS` | **[APPROVAL REQUIRED]** Confirm public vs private exposure & hostname |
| **Genie Agent** | `genie-agent/` (`python:3.12-alpine`, port `8002`, UID `101`) | HTTPS FastAPI SSE streaming service, `genie` schema, LLM API key server-side only | **[APPROVAL REQUIRED]** Choose host & streaming timeout (`>= 360s`) |
| **PostgreSQL 18.6** | Managed Postgres (`sslmode=require`) | TLS-only private access, least-privilege role, daily backups + PITR | **[APPROVAL REQUIRED]** Choose provider (e.g., Neon/RDS), tier & backup window |
| **Redis 7+** | Managed Redis (`rediss://`) | Private VPC/TLS, ACL/auth, shared across ALL API/MCP/Agent replicas | **[APPROVAL REQUIRED]** Choose provider, eviction policy & SLA |
| **Domain, DNS & TLS** | Custom HTTPS domains | TLS 1.2+/1.3 managed certificates, HSTS at edge proxy, WAF/DDoS protection | **[APPROVAL REQUIRED]** Provide domains & DNS registrar |

## 2. Production Configuration & Secret Management

All secrets **must** reside in platform secret managers (never Git, `.env` committed files, Docker build args, or frontend bundles).

| Variable(s) | Scope | Production Requirement |
| --- | --- | --- |
| `APP_ENV` | All backends | `production` (activates `validate_production_safety()` on all 3 services) |
| `LOG_LEVEL` | All backends | `INFO` or higher (`DEBUG` rejected by validators) |
| `DATABASE_URL` / `GENIE_DATABASE_URL` | `commerce-api`, `genie-agent` | Non-localhost TLS Postgres URL (`?sslmode=require`), distinct non-default password |
| `REDIS_URL` | All 3 backends | Mandatory `rediss://` shared Redis instance (rate limiting + SSE Pub/Sub + SSE lease ZSET) |
| `JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET` | `commerce-api`, `mcp-server` | Distinct cryptographically random `>= 32`-byte values (rotate periodically) |
| `GENIE_ENCRYPTION_KEY` | `genie-agent` | Valid non-placeholder 32-byte URL-safe base64 Fernet key |
| `COOKIE_AUTH_ENABLED`, `COOKIE_SECURE`, `COOKIE_SAMESITE` | `commerce-api` | `true`, `true` (HTTPS required), `lax` (or `strict`/`none` matching domain topology) |
| `CORS_ORIGINS`, `GENIE_CORS_ORIGINS`, `MCP_CORS_ORIGINS` | All 3 backends | Exact `https://` frontend origin(s) — no `*`, no `http://` |
| `MCP_ENABLE_DNS_REBINDING_PROTECTION`, `MCP_ALLOWED_HOSTS` | `mcp-server` | `true` + exact production MCP hostname(s) (no `*`, no `localhost`) |
| `ORDER_SIM_ENABLED` | `commerce-api` | `false` in production |
| `ORDER_SSE_*` | `commerce-api` | Defaults: heartbeat `10s`, max `300s`, cap `10`/user, lease `45s`, retention `30d` |
| `GENIE_LLM_PROVIDER`, `GENIE_LLM_BASE_URL`, `GENIE_LLM_API_KEY`, `GENIE_LLM_MODEL` | `genie-agent` | Server-side only; **[APPROVAL REQUIRED]** select paid/higher-TPM tier (free-tier Gemini triggers HTTP 429) |
| `WEATHER_ENABLED`, `WEATHER_LICENSE_ACKNOWLEDGED`, `OPEN_METEO_API_KEY` | `commerce-api` | Set `WEATHER_ENABLED=false` unless commercially licensed (Open-Meteo free tier is non-commercial, CC BY 4.0) |
| `GENIE_STT_*` | `genie-agent` | Keep blank to disable server STT proxy unless provider/consent policy approved |
| `VITE_COMMERCE_API_URL`, `VITE_GENIE_AGENT_URL` | `web` build-time | Exact public `https://` URLs (or empty/same-origin if reverse-proxied through edge Nginx) |

Startup safety: all three backends fail closed if production configuration is weak, incomplete, or insecure (`commerce-api`, `mcp-server`, and `genie-agent` validators verified in G4.1/G4.2).

## 3. Reverse Proxy & SSE Streaming Requirements

- Disable response buffering and caching on `/api/orders/{order_id}/events` and `/api/genie/chat/stream` (`proxy_buffering off; proxy_cache off; X-Accel-Buffering: no; proxy_read_timeout 360s;`).
- Reference config: [`web/nginx.conf`](../web/nginx.conf) (unprivileged port `8080`, `server_tokens off`, `client_max_body_size 1m`, security headers). Enable `Strict-Transport-Security` at the TLS-terminating ingress.

## 4. Operations, Observability & Recovery

- **Health checks:**
  - `commerce-api`: `GET /health` (liveness), `GET /api/health/database` (DB check)
  - `mcp-server`: `GET /health` (liveness), `GET /ready` (Commerce API check)
  - `genie-agent`: `GET /health` (liveness), `GET /health/ready` (DB/API/MCP/encryption/LLM flags)
  - `web`: `GET /healthz` (`200 OK`, `Content-Type: text/plain`)
- **Structured logs:** JSON logs with `request_id` correlation and secret scrubbing (`gsk_*`, `sk-*`, `AIza*`, `AQ.*`, `tg_mcp_*`, `tg_conf_*`, `tg_inv_*`, `tg_grp_*`). Forward to centralized log aggregation (**[APPROVAL REQUIRED]** choose sink & retention).
- **Monitoring / Alerting:** Track `5xx` rate, `/health` & readiness failures, Redis fallback warnings (`rate_limiter_redis_fallback`, `order_sse_limit_redis_fallback`), LLM HTTP `429`/timeout rate, `p95` latency, `ORDER_PLACEMENT_UNCERTAIN` events, and DB connection saturation (**[APPROVAL REQUIRED]** choose APM/error-tracking tool).
- **Backups & Redis recovery:** Follow [`G4_2_DATABASE_RELEASE_RUNBOOK.md`](G4_2_DATABASE_RELEASE_RUNBOOK.md) for Postgres backup/PITR/restore drills. Redis holds ephemeral rate-limit buckets, Pub/Sub fan-out, and TTL-leased SSE slots (`twiggy:sse:conns:*`); on Redis restart, active SSE clients reconcile via PostgreSQL `order_events` (`Last-Event-ID`).
- **Restart & rollback policy:** `restart: unless-stopped` (or orchestrator equivalent); pin immutable image digests; roll back by redeploying previous verified digest (keep additive DB schema intact unless destructive rollback is explicitly approved).
- **Incident response:** Rotate compromised secrets (`JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET`, `GENIE_ENCRYPTION_KEY`, LLM key) immediately, revoke affected MCP tokens/JWTs, preserve logs, and follow database restore runbook for data incidents.

## 5. Scalability Design

- **Multiple `commerce-api` replicas:** Safe — order simulator uses `SELECT ... FOR UPDATE SKIP LOCKED`, rate limiting uses Redis Lua scripts, live SSE wakeup uses Redis Pub/Sub (`twiggy:order_events`), and per-user SSE caps use Redis ZSET leases (`twiggy:sse:conns:{user_id}` with 45s TTL). Verified across 2 live instances in G4.1.
- **Database connection pooling:** Configure `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` against the managed Postgres max-connections cap (SSE streams close their pooled SQLAlchemy session *before* entering the streaming loop).
- **LLM rate limits:** Free-tier Gemini quota is unsuitable for multi-user production traffic; provision paid/dedicated TPM capacity or configure fallback provider before opening traffic.
- **Container hardening:** All 4 app containers run non-root (`UID 101`), `cap_drop: ["ALL"]`, and `no-new-privileges:true`.
