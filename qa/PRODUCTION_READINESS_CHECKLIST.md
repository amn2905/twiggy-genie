# Twiggy Genie — Production Readiness Gate Checklist

**Verdict:** **`NOT READY FOR PRODUCTION`** *(no public deployment performed)*

| # | Gate | Status | Evidence / Blocker |
| --- | --- | --- | --- |
| 1 | All CRITICAL security defects fixed | PASS | `QA-001` (`PATCH /api/profile` JWT-only) fixed & verified |
| 2 | All HIGH security/functional defects fixed | PASS | `QA-002`, `QA-003`, `QA-004` fixed & verified |
| 3 | Core Commerce API tests pass | PASS | `39/39` pytest + `15/15` live QA API |
| 4 | All eight MCP tools pass | PASS | `4/4` unit + `5/5` E2E + `16/16` live SDK QA (`protocol 2025-11-25`) |
| 5 | Auth & cross-user isolation pass | PASS | `18/18` security checks, JWT `jti` revocation, IDOR blocked |
| 6 | Checkout confirmation security passes | PASS | Dual independent approvals, replay/expiry/concurrent/cross-user blocked |
| 7 | Allergen & dietary guardrails pass | PASS | All 4 diets, peanut rejection, `NULL` allergen conservative rejection |
| 8 | Group-order security passes | PASS | `12/12` live QA incl. 3+ participants, safety floor, SSE `group.revoked`, consolidated checkout |
| 9 | Voice verified on supported hardware | **BLOCKED (Manual)** | Headless Chromium probe ran (`2` `en-IN`, `0` `hi-IN` voices); physical mic/speaker hardware testing not executed |
| 10 | Hinglish interaction verified | PASS (with caveat) | Live Groq probe invoked `search_restaurants` + `get_menu` & answered in Hinglish (opened with `"Sure!"`) |
| 11 | Weather integration & fallback pass | PASS | `5/5` live Open-Meteo + fault-injection unit tests (`NaN`, invalid coords, `429`, `503`, missing timestamp) |
| 12 | Frontend browser tests pass | PASS | `19/19` Playwright + `16/16` Vitest |
| 13 | Mobile responsive tests pass | PASS | `35/35` checks (`0 px` overflow across 5 viewports after `QA-016` fix) |
| 14 | Database migrations verified | PASS | Fresh `base → head → repeat → downgrade → head` (`public` + `genie`), `120` restaurants / `3,000` dishes |
| 15 | Official 40-intent evaluation current commit | **PARTIAL / QUOTA-LIMITED** | Bounded live rerun executed on QA stack; full 40-intent rerun pending higher LLM tier quota (historical pre-hardening `40/40` kept separate) |
| 16 | Secret scanning clean | PASS | `0` real leaks in `304` tracked files, `web/dist`, and `3,643` QA log lines |
| 17 | Dev/prod DB untouched | PASS | `twiggy_genie`: `120 / 3,000 / 1 / 0` before and after QA |
| 18 | Dependencies & prod ops hardening | **OPEN** | `zod <4.6.6` HIGH prod advisory (`GHSA-mrhx-c7xc-m3w5`); Open-Meteo commercial terms; Redis rate limiting, `HttpOnly` cookies, TLS/WAF, secret manager, and external pentest pending |
