# Twiggy Genie — Application Security Audit

- **Audit Date:** `2026-12-26`
- **Evaluated Commit:** `d83f049` (built on hardened checkpoint `bb6841a`)
- **Automated Evidence:** `commerce-api` `40/40` pytest, `mcp-server` `9/9` pytest, `genie-agent` `17/17` unit pytest, `evaluations.run_adversarial` **`19/19`**, Playwright **`20/20`**, live edge/Redis probes, `pip-audit`, `npm audit`, Trivy, and tracked-file secret scan.

## 1. Verified Security Controls

| Area | Control | Status |
| --- | --- | --- |
| Password hashing | Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) + dummy verify (`QA-012`) | PASS |
| Session & CSRF | `HttpOnly` `twiggy_access_token` (`SameSite=lax`, `Secure` in prod) + constant-time double-submit `X-CSRF-Token`; zero JWT in browser storage | PASS |
| MCP token scopes | Opaque `tg_mcp_*`, SHA-256 hashed; `PATCH /api/profile` blocked (`403 JWT_REQUIRED`); `mcp:read` blocked on mutations (`403 INSUFFICIENT_SCOPE`) | PASS |
| Internal endpoint | `POST /internal/auth/resolve-mcp-token` hidden from OpenAPI; constant-time `X-Internal-Service-Secret` | PASS |
| Rate limiting | Atomic Redis Lua `INCR`/`PEXPIRE` limiter across all 3 backend services (live `login`: `[401×15, 429×2]`) | PASS |
| Edge headers & CSP | Nginx `server_tokens off`, CSP (`frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, `client_max_body_size 1m`; live `413` on both APIs | PASS |
| Prod config validation | `Settings.validate_production_safety()` verified rejecting all 6 insecure defaults (`JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET`, `*` CORS, `COOKIE_SECURE=false`, blank `REDIS_URL`, `ORDER_SIM_ENABLED=true`) | PASS |
| Dietary, allergen & voice gates | Backend-enforced diets/allergens, `NULL` allergen conservative rejection, non-deceptive UI allergen phrasing, bare spoken `"yes"` blocked, `stt_confidence=None`/`<0.70` fail closed | PASS |
| Optional server STT proxy | Authenticated `POST /api/genie/stt/transcribe`, requires `consent: true` (`400`), `503` when unconfigured, MIME allowlist (`415`), zero audio persistence, server-only key | PASS |
| Markdown / XSS | `react-markdown` + `remark-gfm`, **zero** `rehype-raw`, `javascript:` URLs stripped, `<`/`>` escaped inside `<untrusted_tool_data>` | PASS |
| Dependencies | `npm audit`: **`0`**; `pip-audit`: **`0`** across all 3 Python services | PASS |
| Container images (Trivy) | `web`: **`0 HIGH / 0 CRITICAL / 0 FIXABLE / 0 SECRETS`** after `apk upgrade --no-cache`. Python images: **`0 CRITICAL / 0 SECRETS`**, `setuptools==84.2.1` installed; `53` unfixed Debian `13.8` advisories noted | PASS (fixables) |
| Dockerfile review | Python services run as non-root `appuser`; `web/Dockerfile` now uses strict `npm ci` + `apk upgrade --no-cache` (still binds port 80 as root master; unprivileged Nginx on 8080 recommended for prod) | DOCUMENTED |
| Tracked-repo secret scan | `352` tracked files scanned → **`0` real secrets, `0` private keys, `0` personal emails** (only synthetic test fixtures matching `tg_conf_*`, `tg_inv_*`, `tg_grp_*`, `sk-*`, `gsk_*` in test files) | PASS |

## 2. Open Security Gates

1. **External Penetration Test:** Scope complete in [EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md) — **no independent assessment conducted yet**.
2. **Container Base-Image Hardening:** Pin Docker base images by `@sha256:` digest in CI, migrate `web/Dockerfile` to `nginxinc/nginx-unprivileged` on port `8080`, and re-scan Debian `13.8` once upstream `trixie` patches are published.
3. **Production Infrastructure:** Hosted TLS/WAF, `COOKIE_SECURE=true`, managed secret rotation, private DB/Redis VPC, automated backups/restore drill, and centralized SIEM/alerting ([PRODUCTION_DEPLOYMENT_RUNBOOK.md](../docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)).
4. **Full Live-LLM Adversarial & 40-Intent Coverage:** Requires a higher-quota LLM API key beyond Groq free tier (`8,000 TPM` / `100 RPD`).
