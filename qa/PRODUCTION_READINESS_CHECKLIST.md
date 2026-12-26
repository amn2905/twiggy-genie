# Twiggy Genie — Production Readiness Gate Checklist

- **Evaluated Commit:** `d83f049` (`main` / `origin/main`, built on hardening checkpoint `bb6841a`)
- **Final Verdict:** **`NOT READY FOR PRODUCTION`** *(no public deployment performed)*

| # | Gate | Status | Evidence / Blocker |
| --- | --- | --- | --- |
| 1 | All CRITICAL security defects fixed | PASS | `QA-001` fixed & verified |
| 2 | All HIGH security/functional defects fixed | PASS | `QA-002`, `QA-003`, `QA-004` fixed & verified |
| 3 | Core Commerce API tests pass | PASS | Effective `40/40` pytest (`bb6841a`, unchanged at `d83f049`) |
| 4 | All eight MCP tools pass | PASS | `9/9` pytest (unit + E2E) + prior live SDK `16/16` |
| 5 | Auth, `HttpOnly` cookie, CSRF & IDOR isolation | PASS | Cookie + double-submit `X-CSRF-Token`, zero JWT in browser storage, `jti` revocation |
| 6 | Checkout confirmation & dual approvals | PASS | Replay/expiry/concurrent/cross-user/spoofed-flag attacks blocked |
| 7 | Allergen & dietary guardrails | PASS | All 4 diets, peanut rejection, `NULL` conservative rejection, non-deceptive UI wording |
| 8 | Group-order security | PASS | `12/12` live QA incl. 3+ participants, safety floor, SSE `group.revoked`, consolidated checkout |
| 9 | Voice verified on physical hardware | **BLOCKED (Manual)** | Software/browser-mock tests green; Desktop Chrome/Edge, Android Chrome, iOS Safari hardware testing pending ([VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)) |
| 10 | Hinglish interaction verified | PASS (with caveat) | Automated tests + live Hinglish probe passed; OS Hindi voice & browser code-switching limits remain |
| 11 | Weather fallback & commercial license gate | PASS (code) / **OPEN (prod env)** | `APP_ENV=production` disables free Open-Meteo unless licensed; set `WEATHER_ENABLED=false` in prod until licensed |
| 12 | Frontend unit, build, Playwright & responsive/a11y | PASS | `23/23` Vitest, `20/20` Playwright, `35/35` viewports (`0 px`), `11/11` DOM a11y clean |
| 13 | Database migrations & dev DB untouched | PASS | `twiggy_genie`: **`120 / 3,000 / 1 / 0`** |
| 14 | `npm audit` & `pip-audit` clean | PASS | **`0`** npm vulns; **`0`** Python vulns (`commerce-api` 43, `mcp-server` 40, `genie-agent` 50 pkgs) |
| 15 | Official 40-intent evaluation (`d83f049`) | **BLOCKED (Quota)** | Groq free tier (`8,000 TPM` / `100 RPD`) prevents full `40/40` rerun; no alternate key configured ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)) |
| 16 | Trivy container scan & secret scan | PASS (fixables) / **NOTE** | `web`: **`0 HIGH / 0 CRITICAL / 0 FIXABLE / 0 SECRETS`**. Python images: `0 CRITICAL`, `0` secrets, `setuptools 84.2.1` installed; `53` unfixed Debian `13.8` OS advisories tracked ([DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)) |
| 17 | External penetration test | **PENDING (External)** | Scope complete ([EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md)); third-party test not yet performed |
| 18 | Hosted prod cloud infra & ops | **PENDING (Infra)** | Runbook ready ([PRODUCTION_DEPLOYMENT_RUNBOOK.md](../docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)); TLS/WAF, `COOKIE_SECURE=true`, managed secrets, backups/restore drill, alerting, unprivileged Nginx prod migration not yet provisioned |
