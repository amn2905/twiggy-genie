# Twiggy Genie — Production Deployment & Infrastructure Readiness Runbook

> **Status:** Preparation runbook only. **No public deployment has been executed.**  
> Do not deploy until every gate in [qa/PRODUCTION_READINESS_CHECKLIST.md](../qa/PRODUCTION_READINESS_CHECKLIST.md) is signed off.

## 1. Topology & Edge Protection

| Service | Target Platform | Public Exposure | Edge / TLS Controls |
| --- | --- | --- | --- |
| `web` (React SPA) | Vercel (or Nginx edge) | Public HTTPS only | Managed TLS 1.2+/1.3, HSTS, WAF/DDoS protection, CSP (`frame-ancestors 'none'`), `client_max_body_size 1m` |
| `commerce-api` | Render Web Service | Public HTTPS behind WAF | Managed TLS, `APP_ENV=production`, `COOKIE_SECURE=true`, strict `CORS_ORIGINS`, Redis rate limiter, `1 MiB` body cap |
| `mcp-server` | Render Web Service | Public HTTPS (`/mcp` only) | Managed TLS, DNS rebinding protection, `MCP_ALLOWED_HOSTS` pinned to exact domain, Redis rate limiter |
| `genie-agent` | Render Web Service | Public HTTPS behind WAF | Managed TLS, `COOKIE_SECURE=true`, Fernet key in secret manager, Redis rate limiter, `256 KiB` body cap (`3 MiB` STT proxy only) |
| PostgreSQL 18.6 | Neon / Managed Postgres | **Private / TLS-only (`sslmode=require`)** | IP allowlist/private link, least-privilege DB role, zero public `0.0.0.0/0` access |
| Redis 7 | Managed Redis (TLS `rediss://`) | **Private VPC / TLS-only** | `requirepass`/ACL enabled, TLS enforced, eviction policy `noeviction` or dedicated DB for rate-limit keys |

## 2. Mandatory Production Environment Variables

Configure strictly inside platform **Secret Managers** (Render Environment Groups / Vercel Encrypted Env / Vault) — never commit `.env`:

```bash
APP_ENV=production
LOG_LEVEL=INFO
DATABASE_URL=postgresql+psycopg://<role>:<secret>@<neon-host>/twiggy_genie?sslmode=require
GENIE_DATABASE_URL=postgresql+psycopg://<role>:<secret>@<neon-host>/twiggy_genie?sslmode=require
REDIS_URL=rediss://<user>:<secret>@<redis-host>:6380/0

# Distinct >=32-byte cryptographically random secrets (rotate every 90 days)
JWT_SECRET_KEY=<managed-secret>
INTERNAL_SERVICE_SECRET=<managed-secret>
GENIE_ENCRYPTION_KEY=<fernet-32-byte-base64-secret>

# Strict cookie & CORS settings
COOKIE_AUTH_ENABLED=true
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
CORS_ORIGINS=https://<prod-web-domain>
GENIE_CORS_ORIGINS=https://<prod-web-domain>
MCP_CORS_ORIGINS=https://<prod-web-domain>
MCP_ALLOWED_HOSTS=<prod-mcp-domain>
MCP_ENABLE_DNS_REBINDING_PROTECTION=true

# Disable dev simulator & non-commercial weather free tier unless licensed
ORDER_SIM_ENABLED=false
WEATHER_ENABLED=false
# Commercial weather alternative ONLY when licensed:
# WEATHER_ENABLED=true
# OPEN_METEO_BASE_URL=https://customer-api.open-meteo.com/v1/forecast
# OPEN_METEO_API_KEY=<commercial-key>
# WEATHER_LICENSE_ACKNOWLEDGED=true

# Higher-tier LLM provider with verified TPM/RPD capacity & optional pricing
GENIE_LLM_PROVIDER=openai_compatible
GENIE_LLM_BASE_URL=<provider-base-url>
GENIE_LLM_API_KEY=<managed-secret>
GENIE_LLM_MODEL=<verified-model>

# Optional server-side multilingual STT (keep blank to leave disabled)
GENIE_STT_API_KEY=
```

Startup validation: `commerce-api` provides `Settings.validate_production_safety()` to fail closed if `JWT_SECRET_KEY`/`INTERNAL_SERVICE_SECRET` are weak, `CORS_ORIGINS` contains `*`, `COOKIE_SECURE` is `false`, `REDIS_URL` is blank, or `ORDER_SIM_ENABLED` is `true`.

> **Note:** `commerce-api` also enforces the Open-Meteo commercial license gate inside `weather_service.py`, returning honest `unavailable` in `APP_ENV=production` unless `OPEN_METEO_API_KEY` or `WEATHER_LICENSE_ACKNOWLEDGED=true` is set. Keeping `WEATHER_ENABLED=false` guarantees zero unlicensed external calls.

## 3. Database Backups, Retention & Restore Verification

1. **Automated Backups:** Enable managed daily snapshots + Point-in-Time Recovery (PITR) on Neon / PostgreSQL (minimum 7-day PITR window, 30-day encrypted off-site snapshots).
2. **Encryption:** Confirm AES-256 encryption at rest and TLS 1.2+ in transit (`sslmode=require`).
3. **Quarterly Restore Drill Procedure:**
   - Provision a temporary isolated branch/database (`twiggy_genie_restore_drill`).
   - Restore the latest snapshot / PITR timestamp (never overwrite production).
   - Verify row integrity:
     ```sql
     SELECT count(*) AS restaurants FROM restaurants;
     SELECT count(*) AS dishes FROM dishes;
     SELECT count(*) FROM dishes d LEFT JOIN restaurants r ON d.restaurant_id = r.id WHERE r.id IS NULL;
     ```
   - Verify `alembic current` and `genie.alembic_version_genie` match `HEAD`.
   - Record RTO (target `< 30 min`) and RPO (target `< 5 min` with PITR), then delete the drill database.

## 4. Monitoring, Alerting & Logging

- **Health probes:** `/health` (liveness) on all services; `/api/health/database` on `commerce-api`, `/ready` on `mcp-server`, `/health/ready` on `genie-agent`, and `/healthz` on `web`.
- **Log shipping & redaction:** Forward structured JSON logs to centralized SIEM/log platform (Datadog/Grafana Loki/Axiom). Secret scrubbers redact `gsk_*`, `sk-*`, `tg_mcp_*`, `tg_conf_*`, `tg_inv_*`, and `tg_grp_*`; configure retention (e.g., 30 days) and restrict log read access.
- **Required Alerts:**
  - `5xx` rate `> 1%` over 5 min
  - `/health/ready` failure for `> 2` consecutive checks
  - Redis unavailable / rate-limiter fallback triggered
  - LLM `429`/timeout spike or p95 latency `> 10s`
  - Auth failure spike (`401`/`403` bursts) or `429` spike on `/api/auth/login`
  - Any `ORDER_PLACEMENT_UNCERTAIN` event or unexpected confirmation error spike
  - DB connections `> 80%` of pool limit or storage `> 80%`

## 5. Pre-Launch Checklist (Manual Ops Sign-off)

- [ ] `npm audit`, `pip-audit`, and `trivy` CI gates enabled; upgrade `web/Dockerfile` from `nginx:1.27-alpine` (Alpine `3.21` EOL warning) to a supported Alpine `3.22+` `nginxinc/nginx-unprivileged` image on port `8080`.
- [ ] Python images already digest-pinned to `python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc`; split `pytest` into `requirements-dev.txt` for slimmer production builds.
- [ ] Independent third-party penetration test signed off (see [qa/EXTERNAL_PENTEST_SCOPE.md](../qa/EXTERNAL_PENTEST_SCOPE.md)).
- [ ] Full 40-intent evaluation completed on target release commit with zero unresolved failures or safety violations.
- [ ] Manual physical microphone/speaker voice acceptance matrix signed off.
- [ ] TLS, WAF rules, secret rotation calendar, backups + restore drill, and alerting verified in staging.
