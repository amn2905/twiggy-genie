# Twiggy Genie — Application Security Audit (Post-Hardening)

- **Audit Date:** `2026-12-26`
- **Scope:** `commerce-api`, `mcp-server`, `genie-agent`, `web`, Docker Compose, Nginx, Redis rate limiter, `npm audit`, and post-hardening container logs.
- **Automated Evidence:** `commerce-api` effective `40/40` pytest, `mcp-server` `9/9` pytest, `genie-agent` effective `16/16` pytest, `eval_adversarial/adversarial_report.json` (`19/19 PASS`), Playwright `frontend_results.json` (`20/20 PASS`), live QA edge probes.

## 1. Security Controls Verified

| Area | Control | Result |
| --- | --- | --- |
| Password storage | Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) + dummy verify on unknown email (`QA-012`) | PASS |
| Browser session & CSRF | `HttpOnly` `twiggy_access_token` cookie (`SameSite=lax`, `Secure` flag in prod) + constant-time double-submit `X-CSRF-Token` on mutating methods; JWT kept in JS memory only (**zero** JWT in `localStorage`/`sessionStorage`) | PASS (Vitest + Playwright) |
| JWT security | Short-lived HS256 JWT, `iss`/`aud`/`typ`/`jti`/`exp`/`iat` checks, DB-backed `jti` revocation on logout, cookie cleared on logout | PASS |
| MCP bearer tokens | Opaque `tg_mcp_*` returned once, SHA-256 stored; `PATCH /api/profile` blocked (`403 JWT_REQUIRED`, `QA-001`); `mcp:read` blocked on mutations (`403 INSUFFICIENT_SCOPE`, `QA-002`) | PASS |
| Internal endpoint | `POST /internal/auth/resolve-mcp-token` hidden from OpenAPI; constant-time `X-Internal-Service-Secret` (`401` missing/wrong) | PASS |
| Distributed rate limiting | Atomic Redis Lua `INCR`/`PEXPIRE` limiter with SHA-256 hashed keys across `commerce-api`, `mcp-server`, `genie-agent` (multi-instance test passed; live `/api/auth/login`: `[401×15, 429×2]`) | PASS |
| Request body limits | `1 MiB` (`1,048,576` B) limit enforced across Nginx (`client_max_body_size 1m`), `commerce-api`, and `genie-agent` | PASS (`413 PAYLOAD_TOO_LARGE` live on both APIs) |
| HTTP security headers & CSP | Nginx `server_tokens off`, `Content-Security-Policy` (`frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`; API HSTS in prod | PASS (verified live) |
| Production safety validator | `validate_production_safety()` & Open-Meteo commercial license gate (`APP_ENV=production` disables free `api.open-meteo.com` unless key/license acknowledged) | PASS (pytest) |
| Dietary & allergen guardrails | Backend-enforced `veg`/`jain`/`eggetarian`/`nonveg`, peanut rejection, `NULL` allergen conservative rejection (`ALLERGEN_DATA_UNKNOWN`), closed restaurant `R013` blocked | PASS |
| Confirmation & approvals | Single-use SHA-256 `confirmation_id`, Fernet-encrypted pending actions, dual independent approvals, spoofed flags ignored, replay/expiry/cross-user/modified-cart rejected, concurrent `[201, 409]` | PASS |
| Group-order isolation | Hashed `tg_inv_*` invites in `#invite=` hash fragment, usage-limit enforcement, outsider `403`, authenticated safety floor (`QA-005`), SSE `group.revoked` (`QA-003`), live approval revalidation (`QA-004`) | PASS |
| Prompt-injection defense | Untrusted data framed in `<untrusted_tool_data>` with `<`/`>` escaped (`\u003c`/`\u003e`, `QA-008`), direct LLM `place_order` blocked | PASS |
| Frontend dependencies | `npm --prefix web audit` → **`0` vulnerabilities** (`zod@^4.6.7`, `vitest@4.1.12`, `jsdom@29.1.1`; see [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)) | PASS |
| Secret scanning | `2,123` post-hardening QA container log lines (`commerce-api` `1,192`, `mcp-server` `882`, `genie-agent` `49`) → **`0` real leaks** | PASS |

## 2. Open Security & Release Items

1. **Python & Container Scanning:** `pip-audit` and `Trivy` are not installed on this host; run both in CI prior to production deployment.
2. **Independent Third-Party Penetration Test:** Scope documented in [EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md) — **not yet executed**.
3. **Full Live-LLM Adversarial Coverage:** Archived `19/19` suite verifies deterministic/MCP boundaries; full live-LLM adversarial testing across all 8 prompt-injected dataset restaurants remains bounded by Groq free-tier quota.
4. **Production Cloud Infrastructure:** TLS termination, WAF, `COOKIE_SECURE=true`, managed Redis/Postgres, secret manager rotation, automated backups, and centralized alerting are not yet provisioned (no public deployment performed).
5. **CSP Tightening (Enhancement):** `style-src` currently permits `'unsafe-inline'` for Tailwind/inline styles; nonce-based styles can be evaluated in a future hardening pass.
