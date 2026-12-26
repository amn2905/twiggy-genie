# Twiggy Genie — Application Security Audit

- **Audit Date:** `2026-12-26`
- **Base Commit:** `d83f049` (on hardening checkpoint `bb6841a`)
- **Automated Evidence:** `commerce-api` `40/40` pytest (Alpine), `mcp-server` `9/9` pytest (Alpine unit + E2E), `genie-agent` `17/17` unit pytest (Alpine), `evaluations.run_adversarial` **`19/19`**, Playwright **`20/20`**, `pip-audit` (`0`), `npm audit` (`0`), Trivy (`0` OS CVEs across all 4 images), tracked-repo secret scan (`0` real leaks).

## 1. Verified Security Controls

| Area | Control | Status |
| --- | --- | --- |
| Password hashing | Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) + dummy verify (`QA-012`) | PASS |
| Session & CSRF | `HttpOnly` `twiggy_access_token` (`SameSite=lax`, `Secure` in prod) + constant-time double-submit `X-CSRF-Token`; zero JWT in browser storage | PASS |
| MCP token scopes | Opaque `tg_mcp_*`, SHA-256 hashed; `PATCH /api/profile` blocked (`403 JWT_REQUIRED`); `mcp:read` blocked on mutations (`403 INSUFFICIENT_SCOPE`) | PASS |
| Internal endpoint | `POST /internal/auth/resolve-mcp-token` hidden from OpenAPI; constant-time `X-Internal-Service-Secret` | PASS |
| Rate limiting | Atomic Redis Lua `INCR`/`PEXPIRE` limiter across all 3 backend services (live `login`: `[401×15, 429×2]`) | PASS |
| Edge headers & CSP | Nginx `server_tokens off`, CSP (`frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, `client_max_body_size 1m`; live `413` on both APIs | PASS |
| Prod config validation | `Settings.validate_production_safety()` rejects weak secrets, `*` CORS, `COOKIE_SECURE=false`, blank `REDIS_URL`, `ORDER_SIM_ENABLED=true` | PASS |
| Dietary, allergen & voice gates | Backend-enforced diets/allergens, `NULL` conservative rejection, non-deceptive UI allergen phrasing, bare spoken `"yes"` blocked, `stt_confidence=None`/`<0.70` fail closed | PASS |
| Optional server STT proxy | Authenticated `POST /api/genie/stt/transcribe`, requires `consent: true` (`400`), `503` when unconfigured, MIME allowlist (`415`), zero audio persistence, server-only key | PASS |
| Markdown / XSS | `react-markdown` + `remark-gfm`, zero `rehype-raw`, `javascript:` URLs stripped, `<`/`>` escaped in `<untrusted_tool_data>` | PASS |
| Dependencies (`npm` & `pip-audit`) | **`0`** npm vulns; **`0`** Python vulns across all 3 services | PASS |
| Container security (Trivy) | Digest-pinned `python:3.12-alpine` (`0` OS CVEs, `0` runtime PyPI CVEs, `0 CRITICAL`, `0 SECRETS`, `setuptools==84.2.1` verified) and `nginx:1.27-alpine` + `apk upgrade` (`0 HIGH`, `0 CRITICAL`, `0 SECRETS`); non-root `appuser` + native `HEALTHCHECK` on Python images | PASS (see residual notes) |
| Secret scan | `352` tracked files scanned → **`0` real secrets, `0` private keys, `0` personal emails** | PASS |

## 2. Classification of Findings

- **Fixed vulnerabilities:** `QA-001`–`QA-014`, `QA-016`–`QA-017`; `npm audit` `zod`/`vitest`/`jsdom`; `web` container `80` Alpine CVEs (`77 HIGH + 3 CRITICAL → 0`); Python containers `53` Debian `13.8` OS CVEs eliminated via Alpine `3.25.1` migration; runtime `setuptools` upgraded `70.3.0 → 84.2.1`.
- **Unconfirmed / scanner artifact:** `1` stale Docker Official Images SBOM attestation entry per Python image (`pkg:pypi/setuptools@70.3.0`, `PkgPath: None`; actual runtime verified `84.2.1`).
- **Residual risks (documented):** `nginx:1.27-alpine` base OS Alpine `3.21` EOL warning (upgrade to newer supported Nginx Alpine + `nginxinc/nginx-unprivileged:8080` before prod); `pytest` bundled inside Python images for QA parity.
- **Pending external assessments:** Independent third-party penetration test ([EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md)), physical voice hardware testing ([VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)), full `40/40` current-commit AI evaluation ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)), and cloud infrastructure provisioning ([PRODUCTION_DEPLOYMENT_RUNBOOK.md](../docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)).
