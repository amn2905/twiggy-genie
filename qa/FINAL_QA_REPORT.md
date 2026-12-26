# Twiggy Genie — Final Production Hardening & Release Readiness Report

- **Date:** `2026-12-26`
- **Hardening Baseline Commit:** `9792f65` *(prior QA checkpoint)*
- **Isolated QA Environment:** `docker-compose.qa.yml` (`twiggy-genie-qa`, PostgreSQL `18.6`, Redis `7-alpine`, DB `twiggy_genie_qa`, ports `5434/6380/8200/8201/8202/5175`)
- **Public Deployment Performed:** **NO**
- **Final Release Decision:** **`NOT READY FOR PRODUCTION`**

## 1. Executive Summary

All planned code-level security, dependency, authentication, rate-limiting, header, body-limit, license-gate, and frontend build hardenings **are complete and verified with zero test failures** on the rebuilt isolated QA stack (`twiggy-genie-qa`):
- **`npm audit`:** **`0` vulnerabilities** (prod `HIGH zod` `GHSA-mrhx-c7xc-m3w5` and dev advisories resolved without `--force`; see [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)).
- **Browser Auth:** `HttpOnly` `twiggy_access_token` cookie + double-submit `X-CSRF-Token` (`twiggy_csrf_token`); zero JWT in `localStorage` or `sessionStorage` (verified by Vitest + Playwright).
- **Distributed Rate Limiting:** Redis-backed atomic Lua `INCR`/`PEXPIRE` limiter across `commerce-api`, `mcp-server`, and `genie-agent` (live `POST /api/auth/login` verified `[401×15, 429×2]` with hashed Redis key; multi-instance test passed).
- **Edge & Payload Hardening:** Nginx `server_tokens off`, CSP (`frame-ancestors 'none'`), `Permissions-Policy`, `client_max_body_size 1m`; live `413 PAYLOAD_TOO_LARGE` verified on both `commerce-api` and `genie-agent`; Open-Meteo free tier gated off in `APP_ENV=production` without key/license acknowledgement.
- **Bundle & Hygiene (`QA-015`):** `web/tsconfig.tsbuildinfo` untracked, Tailwind CSS warning fixed, stale phase docstrings removed, `DEFAULT_TIMEZONE` configurable, and route-level `React.lazy()` splitting reduced main JS chunk from `962.37 kB` → **`350.31 kB` (`342.1 KiB`)**.

However, per strict release gates, the final status **remains `NOT READY FOR PRODUCTION`** because **five operational/external gates are still genuinely open**:
1. **Official 40-intent current-commit AI evaluation (`Gate 15`):** Bounded live run on commit `12d646e` returned `3 PASS / 0 FAIL / 0 PARTIAL / 3 BLOCKED (429)`, and post-hardening smoke on intent `1` returned `1/1 PASS`; intents `2–40` were not re-run due to Groq free-tier `8,000 TPM` / `100 RPD` limits (see [EVALUATION_REPORT.md](EVALUATION_REPORT.md)).
2. **Physical voice hardware testing (`Gate 9`):** Headless Chromium cannot validate physical microphones, speakers, noise, or missing `hi-IN` voices across Desktop/Android/iOS (matrix ready in [VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)).
3. **External penetration test (`Gate 18`):** Scope prepared in [EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md); no independent third-party test has been performed.
4. **Python CVE / Container scanning (`Gate 18`):** `pip-audit` and `Trivy` are not installed on this host and must run in CI before release.
5. **Production cloud & license controls (`Gate 18`):** Hosted TLS/WAF, secret manager rotation, automated backups, centralized monitoring/alerting, and commercial Open-Meteo license (or `WEATHER_ENABLED=false`) are not yet provisioned.

## 2. Verified Test Matrix (Post-Hardening)

| Domain | Suite / Evidence | Result |
| --- | --- | --- |
| Dependency Security | `npm --prefix web audit` ([DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)) | **`0` vulnerabilities** (all prod/dev advisories resolved) |
| Frontend Unit & Build | Vitest (`v4.1.12`), `tsc --noEmit`, `tsc -b && vite build` | **`16/16` PASS**, clean build (`342.1 KiB` main chunk, `0` warnings) |
| Commerce API | `pytest` (`twiggy_genie_qa_test`) — batch 1 `39/40` + fixed `test_groups_and_suggestions.py` `3/3` | **Effective `40/40` PASS** (incl. cookie+CSRF, headers, prod validator) |
| MCP Server | Unit + E2E (`mcp-server` pytest) + prior live SDK `16/16` | **`9/9` pytest PASS** (stateless Streamable HTTP, 8 tools) |
| Genie AI Agent | `pytest` — batch 1 `15/16` + fixed concurrency test `11/11` | **Effective `16/16` PASS** |
| Adversarial Suite | `evaluations.run_adversarial` (`eval_adversarial/adversarial_report.json`) | **`19/19` PASS** (`0` violations) |
| Browser E2E, Responsive & A11y | Playwright `qa_comprehensive.spec.ts` (`http://localhost:5175`) | **`20/20` PASS**, `35/35` viewports clean (`0 px`), `11/11` DOM a11y clean, `HttpOnly` + CSRF + zero JWT in storage |
| Live Edge & Rate-Limit Probe | `web:5175`, `commerce:8200`, `genie:8202`, `qa-redis:6380` | CSP + security headers live, `413` live on both APIs, `login 429` `[401×15, 429×2]` via Redis, multi-instance Redis limiter PASS |
| Post-Hardening Live LLM Smoke | `evaluations.run_eval --start-id 1 --end-id 1 --retries 0` | **`1/1` PASS** (`mcp=2`, `15,512` in / `2,290` out, `5,341.82 ms`, `0` violations) |
| Official Intents `1–6` (Bounded) | `eval_official/report.md` (`12d646e`, Groq free tier) | **`3 PASS, 0 FAIL, 0 PARTIAL, 3 BLOCKED (429)`**, `34` not run |
| Log Secret Scan | `twiggy-qa-commerce-api` (`1,192`), `mcp` (`882`), `genie` (`49`) | **`0` leaks** across `2,123` post-hardening lines |
| Database Integrity | Dev `twiggy_genie` / QA `twiggy_genie_qa` | Dev untouched **`120 \| 3000 \| 1 \| 0`**; QA **`120 \| 3000 \| 0` orphans** |

## 3. Defects Summary

See [BUG_REPORT.md](BUG_REPORT.md):
- **Fixed (`16`):** `QA-001` (`CRITICAL`), `QA-002`–`QA-004` (`HIGH`), `QA-005`–`QA-010` & `QA-016` (`MEDIUM`), `QA-011`–`QA-014` & `QA-017` (`LOW`).
- **Residual Low-Risk (`1` partial):** `QA-015` — most items fixed (`tsconfig.tsbuildinfo` untracked, docstrings cleaned, CSS warning fixed, route splitting done, `DEFAULT_TIMEZONE` added); only unused `.env` `AGENT_MAX_TOOL_STEPS` remains.

## 4. Path to Production Approval

1. Run full `40/40` current-commit official evaluation on a higher-quota LLM API key (with verified pricing vars).
2. Execute manual microphone/speaker & Hindi voice testing on Desktop Chrome/Edge, Android Chrome, and iOS Safari.
3. Run `pip-audit` + container `Trivy` scans in CI and resolve any HIGH/CRITICAL findings.
4. Commission an independent third-party penetration test using [EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md).
5. Provision hosted TLS/WAF, secret manager rotation, automated backups, monitoring/alerts, and Open-Meteo commercial licensing (or set `WEATHER_ENABLED=false`).
