# Twiggy Genie — G4.3 Production Infrastructure & Config Readiness Review

- **Audit date:** `2026-12-27`
- **Action taken:** Read-only code & configuration review. **Zero** services provisioned, **zero** subscriptions purchased, **zero** deployments executed.
- **Reference plan:** [`docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`](../../../docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md)

## 1. Infrastructure Decisions Matrix (All Pending Owner Approval)

| Area | Repo Readiness | Required Production Action | Status |
| --- | --- | --- | :---: |
| **Hosting provider** | Independent Dockerfiles for `commerce-api`, `mcp-server`, `genie-agent`, `web` | Select container host / static SPA host, region, SLA & budget | **`[APPROVAL REQUIRED]`** |
| **Domain & DNS** | `CORS_ORIGINS`, `GENIE_CORS_ORIGINS`, `MCP_CORS_ORIGINS`, `MCP_ALLOWED_HOSTS` configurable | Provide production domains & DNS registrar | **`[APPROVAL REQUIRED]`** |
| **TLS termination** | Containers listen HTTP internally (`8000/8001/8002/8080`) | Terminate TLS 1.2+/1.3 at managed ingress/load balancer; redirect HTTP→HTTPS | **`[APPROVAL REQUIRED]`** |
| **HSTS at ingress** | Intentionally omitted on local HTTP loopback (`web/nginx.conf` line 65 comment) | Enable `Strict-Transport-Security: max-age=31536000; includeSubDomains` at TLS ingress | **`[APPROVAL REQUIRED]`** |
| **Managed PostgreSQL (`18.6`)** | `normalize_database_url()` accepts `postgres://` & preserves `?sslmode=require` (Neon/RDS ready) | Provision private/TLS Postgres with least-privilege role (`public` + `genie` schemas) | **`[APPROVAL REQUIRED]`** |
| **Managed Redis (`7+`)** | Shared `REDIS_URL` wired for rate limits, Pub/Sub SSE & distributed ZSET leases | Provision private TLS `rediss://` Redis shared by **all** API/MCP/Agent replicas | **`[APPROVAL REQUIRED]`** |
| **Secret management** | `.env` gitignored; fail-closed startup validators; zero secrets in images/bundles | Inject `JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET`, `GENIE_ENCRYPTION_KEY`, `DATABASE_URL`, `REDIS_URL`, `GENIE_LLM_API_KEY` via platform secret manager | **`[APPROVAL REQUIRED]`** |
| **Logging & monitoring** | Structured JSON logs with `request_id` & secret scrubbing across backends | Wire centralized log sink, uptime checks, `5xx`/429/Redis-fallback metrics & dashboards | **`[APPROVAL REQUIRED]`** |
| **Alerting** | Health/readiness endpoints ready (`/health`, `/api/health/database`, `/ready`, `/health/ready`, `/healthz`) | Define alert thresholds & on-call routing | **`[APPROVAL REQUIRED]`** |
| **Backup retention & restore testing** | `pg_dump -Fc` (`217K`) + restore drill verified on QA (`0005` / `g001`) | Configure automated daily backups + PITR retention & schedule quarterly restore drills | **`[APPROVAL REQUIRED]`** |
| **Resource limits & scaling** | Multi-replica `commerce-api` verified (`SELECT FOR UPDATE SKIP LOCKED`, Redis SSE leases); `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` configurable | Set container CPU/memory limits, HPA/replica targets & tune pool caps against Postgres max conns | **`[APPROVAL REQUIRED]`** |
| **Health checks & rollback** | All 4 Dockerfiles define `HEALTHCHECK`; additive `0004`/`0005` schema allows image rollback | Deploy by immutable registry `@sha256:` digest; keep previous verified digest for instant rollback | **READY (design)** |

## 2. Mandatory Production Flags & Validator Audit (Code Inspected)

| Flag | Production Requirement | Enforced in `validate_production_safety()`? | Verified Source |
| --- | --- | :---: | --- |
| `ORDER_SIM_ENABLED` | **`false`** | **YES** (`commerce-api`) | `commerce-api/app/core/config.py:199-200` |
| `WEATHER_ENABLED` | **`false`** *(unless paid commercial Open-Meteo license + `WEATHER_LICENSE_ACKNOWLEDGED=true`)* | **NO — config enforcement gap!** | `commerce-api/app/core/config.py:92-99` (default `True`! Must be explicitly set `false` in staging/prod env; recommended future validator hardening) |
| `COOKIE_SECURE` | **`true`** | **YES** (`commerce-api`) | `commerce-api/app/core/config.py:195-196` |
| `CORS_ORIGINS` (all 3) | Exact `https://` origins, no `*` | **YES** (`mcp`, `genie`); `commerce-api` checks no `*` | `config.py` (all 3 services) |
| `LOG_LEVEL != DEBUG` | `INFO` or higher | **YES** (`mcp`, `genie`); **NO** (`commerce-api` gap) | `mcp-server/app/config.py:78-79`, `genie-agent/app/config.py:249-250` |
| Non-localhost `DATABASE_URL` | Required in prod | **YES** (`genie`); **NO** (`commerce-api` gap) | `genie-agent/app/config.py:259-261` |
| `REDIS_URL` | Required (`rediss://` in prod) | **YES** (all 3 services check non-empty) | `commerce-api`, `mcp-server`, `genie-agent` `config.py` |
| Secrets non-embedded | Zero secrets in images/bundles | **PASS** (`CLEAN_FRONTEND_BUNDLE`, Trivy `0` secrets across all 4 images) | `g4_2_2/trivy_final_report.md`, `g4_3/trivy/` |
| `web` build-time URLs | Staging/prod `https://` (or same-origin) | **Must rebuild** `web` (QA image bakes `http://127.0.0.1:8200` & `:8202`) | `docker-compose.qa.yml:186-188` |

## 3. Low / Recommended Hardening Items Prior to Production

1. Extend `commerce-api`'s `validate_production_safety()` to fail closed on: (a) `LOG_LEVEL=DEBUG`, (b) localhost `DATABASE_URL`, (c) `WEATHER_ENABLED=true` without `WEATHER_LICENSE_ACKNOWLEDGED=true`, and (d) `http://` `CORS_ORIGINS`.
2. In `web/nginx.conf`, tighten production `CSP` `connect-src` (remove `localhost:*` / `127.0.0.1:*` for prod builds) and ensure security headers apply consistently inside `location /assets/`.
3. Verify `docker-compose.yml` dev defaults (`ORDER_SIM_ENABLED=true`, `WEATHER_ENABLED=true`, `COOKIE_SECURE=false`) are **never** copied verbatim to staging/prod.
