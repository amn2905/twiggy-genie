# Twiggy Genie — Owner Deployment Checklist

> **Scope:** Independent owner-operated deployment to staging/production. No deployments, cloud provisioning, registry pushes, or production migrations were executed by this audit.

## 1. Repository & Source Hygiene
- `[ ]` Review uncommitted closure changes (`git status -s` / `git diff`).
- `[x]` Untrack generated Playwright artifact: `git rm --cached web/test-results/.last-run.json` (completed in release freeze; include staged deletion in commit).
- `[ ]` Commit and tag release candidate (`main` currently at `d9db22f`).
- `[ ]` **Owner decision (not a code defect):** Decide the repository licensing model separately (no `LICENSE` file has been created or selected).
- `[ ]` Optional: add an ESLint script to `web/package.json`.

## 2. Cloud Infrastructure & Network Security
- `[ ]` Provision managed PostgreSQL `18.6` (e.g., Neon with `?sslmode=require`, PITR enabled, strong non-default password).
- `[ ]` Provision managed Redis `7+` (`rediss://` TLS, auth enabled, persistence as appropriate for rate-limit/SSE coordination).
- `[ ]` Provision TLS 1.2+/1.3 ingress/reverse proxy with HSTS (`Strict-Transport-Security: max-age=31536000; includeSubDomains`).
- `[ ]` Restrict `commerce-api`, `mcp-server`, and `genie-agent` to private/internal networking where possible; expose only `web`, public API ingress, and authenticated `/mcp`.
- `[x]` Tighten `Content-Security-Policy` `connect-src` in `web/nginx.conf` via `CSP_CONNECT_ORIGINS` (default empty = `'self'` only; configure exact `https://` origins in prod if cross-origin).
- `[ ]` Configure centralized log aggregation (verify structured JSON logs redact JWTs/keys/URLs) and alerting (`5xx` rate, DB pool timeouts, Redis fallback warnings, latency p95, disk/memory).

## 3. Secrets & Production Environment Variables
- `[ ]` Store all secrets in a secret manager (never commit `.env` or pass secrets via build args).
- `[ ]` Generate unique cryptographic values:
  - `JWT_SECRET_KEY` (>= 32 random bytes, non-placeholder)
  - `INTERNAL_SERVICE_SECRET` (>= 32 random bytes, distinct from JWT secret)
  - `GENIE_ENCRYPTION_KEY` (valid Fernet base64 URL-safe 32-byte key)
  - `GENIE_LLM_API_KEY` (paid/sufficient-TPM LLM provider key)
- `[ ]` Set mandatory fail-closed production flags:
  - `APP_ENV=production`
  - `LOG_LEVEL=INFO` (never `DEBUG`)
  - `ORDER_SIM_ENABLED=false`
  - `COOKIE_AUTH_ENABLED=true`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax` (or `strict`)
  - `RATE_LIMIT_ENABLED=true`, `REDIS_URL=rediss://...`
  - `CORS_ORIGINS` / `MCP_CORS_ORIGINS` / `GENIE_CORS_ORIGINS` = exact `https://` frontend origins (no `*`)
  - `MCP_ENABLE_DNS_REBINDING_PROTECTION=true`, `MCP_ALLOWED_HOSTS` = exact production hostname(s) (no `*`/`localhost`)
  - `WEATHER_ENABLED=false` (unless commercial Open-Meteo API key/license is procured or `WEATHER_LICENSE_ACKNOWLEDGED=true`)
  - `COMMERCE_API_BASE_URL` and `MCP_SERVER_URL` = non-localhost production/internal URLs

## 4. Concurrency & Pool Sizing
- `[ ]` Configure `COMMERCE_UVICORN_WORKERS`, `MCP_UVICORN_WORKERS`, `GENIE_UVICORN_WORKERS`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, `GENIE_DB_POOL_SIZE`, `GENIE_DB_MAX_OVERFLOW`, and `REDIS_MAX_CONNECTIONS` using `PERFORMANCE_CONFIGURATION_GUIDE.md`.
- `[ ]` Verify total `replicas × workers × (pool_size + max_overflow)` stays `< 80%` of PostgreSQL `max_connections` (or configure PgBouncer).

## 5. Container Build, Registry & Security Gates
- `[ ]` Rebuild `web` with production `VITE_COMMERCE_API_URL` and `VITE_GENIE_AGENT_URL` (no localhost baked into `dist/`).
- `[ ]` Push all 4 images (`commerce-api`, `mcp-server`, `genie-agent`, `web`) to a private registry.
- `[ ]` Run Trivy (`--scanners vuln,secret`) against the pushed immutable registry manifest digests (`@sha256:...`).
- `[ ]` Deploy strictly by immutable `@sha256:` digest with non-root user, `no-new-privileges`, and `CapDrop: [ALL]`.

## 6. Database Migration Execution
- `[ ]` Follow `MIGRATION_EXECUTION_RUNBOOK.md` step-by-step (backup → test-restore → `alembic upgrade head` for `commerce-api` and `genie-agent` → seed only if empty → verify counts/health).
- `[ ]` Keep `twiggy_genie` local dev DB untouched unless upgrading intentionally.

## 7. Post-Deploy & External Acceptance Gates (Before Public Launch)
- `[ ]` Verify `/health`, `/api/health/database`, `/ready`, `/health/ready`, `/healthz`, auth/cookie/CSRF, single `Cache-Control` + security headers on `/assets/*`, login `429`, and SSE live updates.
- `[ ]` Execute staging load test matching expected peak traffic (include SSE + concurrent checkouts + LLM turns).
- `[ ]` Obtain live LLM quota and pass `test_llm_live.py`, official **Intent #40**, and live browser **Journey D (EN & Hinglish)**.
- `[ ]` Complete physical voice/TTS matrix `V-01..V-12` (`qa/results/g4_3/voice_acceptance_plan.md`) or record a formal voice-beta waiver.
- `[ ]` Execute Cursor Desktop MCP check (`qa/results/g4_3/cursor_mcp_verification.md`) if claiming Cursor Desktop support.
- `[ ]` Complete authorized third-party staging penetration test (`qa/results/g4_3/pentest_scope.md`) and remediate any findings before public launch.
