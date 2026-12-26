# Twiggy Genie — Production Readiness Gate Checklist

**Verdict:** **`NOT READY FOR PRODUCTION`** *(no public deployment performed)*

| # | Gate | Status | Evidence / Blocker |
| --- | --- | --- | --- |
| 1 | All CRITICAL security defects fixed | PASS | `QA-001` (`PATCH /api/profile` JWT-only) fixed & verified |
| 2 | All HIGH security/functional defects fixed | PASS | `QA-002`, `QA-003`, `QA-004` fixed & verified |
| 3 | Core Commerce API tests pass | PASS | Effective `40/40` pytest (`twiggy_genie_qa_test`: `39/40` + fixed `3/3`) |
| 4 | All eight MCP tools pass | PASS | `9/9` pytest (unit + E2E) + live SDK `16/16` (`protocol 2025-11-25`) |
| 5 | Auth, cookie/CSRF & cross-user isolation pass | PASS | `HttpOnly` cookie + double-submit `X-CSRF-Token`, no JWT in browser storage, `jti` revocation, IDOR blocked |
| 6 | Checkout confirmation security passes | PASS | Dual independent approvals, replay/expiry/concurrent/cross-user blocked |
| 7 | Allergen & dietary guardrails pass | PASS | All 4 diets, peanut rejection, `NULL` allergen conservative rejection |
| 8 | Group-order security passes | PASS | `12/12` live QA incl. 3+ participants, safety floor, SSE `group.revoked`, consolidated checkout |
| 9 | Voice verified on supported physical hardware | **BLOCKED (Manual)** | Automated probes & matrix ready ([VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)); physical mic/speaker testing pending |
| 10 | Hinglish interaction verified | PASS (with caveat) | Live Groq probe invoked `search_restaurants` + `get_menu` & answered in Hinglish (opened with `"Sure!"`) |
| 11 | Weather integration, fallback & license gate pass | PASS (code) / **OPEN (license)** | `5/5` live Open-Meteo + fault tests + `APP_ENV=production` commercial gate; license/key or `WEATHER_ENABLED=false` required for commercial launch |
| 12 | Frontend unit, build & browser tests pass | PASS | `16/16` Vitest (`v4.1.12`), `20/20` Playwright, `342.1 KiB` split main chunk (`0` warnings) |
| 13 | Mobile responsive & DOM a11y tests pass | PASS | `35/35` viewports (`0 px` overflow) + `11/11` DOM a11y clean |
| 14 | Database migrations & integrity verified | PASS | Fresh `base → head → repeat → downgrade → head` (`public` + `genie`), QA `120 / 3,000 / 0` orphans |
| 15 | Official 40-intent evaluation (current commit) | **PARTIAL / QUOTA-LIMITED** | Post-hardening intent `1` **`1/1 PASS`**; bounded `1–6` run (`12d646e`): `3 PASS / 0 FAIL / 0 PARTIAL / 3 BLOCKED (429)`; full `40/40` rerun pending higher LLM tier quota |
| 16 | Secret scanning & dependency audit (`npm`) | PASS | `0` leaks in `2,123` post-hardening QA log lines & tracked files; `npm audit`: **`0` vulnerabilities** ([DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)) |
| 17 | Dev/prod DB untouched | PASS | `twiggy_genie`: **`120 / 3,000 / 1 / 0`** before and after QA |
| 18 | Edge hardening vs external ops/pentest | **PARTIAL — OPEN** | **Done:** Redis distributed rate limiter (`429`), `413` body limits, Nginx CSP + `server_tokens off`, `validate_production_safety()`. **Open:** `pip-audit` & `Trivy` CI scans, third-party pentest ([EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md)), hosted TLS/WAF, secret manager, backups, monitoring |
