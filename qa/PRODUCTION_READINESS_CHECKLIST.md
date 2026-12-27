# Twiggy Genie — Production Readiness Gate Checklist

- **Base Commit:** `d83f049` (`main` / `origin/main`, on `bb6841a`)
- **Final Verdict:** **`NOT READY FOR PRODUCTION`** *(no public deployment performed)*

| # | Gate | Status | Evidence / Blocker |
| --- | --- | --- | --- |
| 1 | All CRITICAL security defects fixed | PASS | `QA-001` fixed & verified |
| 2 | All HIGH security/functional defects fixed | PASS | `QA-002`, `QA-003`, `QA-004` fixed & verified |
| 3 | Core Commerce API tests pass | PASS | Effective `40/40` pytest on Alpine `python:3.12-alpine` |
| 4 | All eight MCP tools pass | PASS | `9/9` pytest (unit + live E2E) on Alpine `python:3.12-alpine` |
| 5 | Auth, `HttpOnly` cookie, CSRF & IDOR isolation | PASS | Verified on Alpine QA stack |
| 6 | Checkout confirmation & dual approvals | PASS | Replay/expiry/concurrent/cross-user/spoofed-flag attacks blocked |
| 7 | Allergen & dietary guardrails | PASS | All 4 diets, peanut rejection, `NULL` conservative rejection, non-deceptive UI wording |
| 8 | Group-order security | PASS | `12/12` live QA + regression tests |
| 9 | Voice verified on physical hardware | **BLOCKED (Manual)** | Software tests green; Desktop Chrome/Edge, Android Chrome, iOS Safari hardware testing pending ([VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)) |
| 10 | Hinglish interaction verified | PASS (with caveat) | Automated + live Hinglish probe passed; OS Hindi voice limits remain |
| 11 | Weather fallback & commercial license gate | PASS (code) / **OPEN (prod env)** | Set `WEATHER_ENABLED=false` in prod unless commercially licensed |
| 12 | Frontend unit, build, Playwright & responsive/a11y | PASS | `23/23` Vitest, `20/20` Playwright, `35/35` viewports, `11/11` a11y clean |
| 13 | Database migrations & dev DB untouched | PASS | `twiggy_genie`: **`120 / 3,000 / 1 / 0`** |
| 14 | `npm audit` & `pip-audit` clean | PASS | **`0`** npm vulns; **`0`** Python vulns |
| 15 | Official 40-intent evaluation (live Gemini) | **PASS (with UX caveat)** | Post-fix live Gemini run (`eval-20261227T015504Z-c4122e`): **`40 PASS, 0 FAIL, 0 PARTIAL, 0 BLOCKED`** (`0/0/0/0` violations, `129` MCP calls; prior `39/40` run `eval-20261226T063726Z-6eceac` preserved). Caveat: intents `[1, 15, 34, 40]` hit the 8-call turn limit and returned fallback text ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)) |
| 16 | Container security (Trivy) & secret scan | PASS (runtime) / **NOTE** | **`0` OS CVEs, `0` runtime PyPI CVEs, `0 CRITICAL`, `0 SECRETS`** across all 4 digest-pinned Alpine images; note stale upstream `setuptools@70.3.0` attestation SBOM & Alpine `3.21` EOL warning on `web` ([DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md)) |
| 17 | External penetration test | **PENDING (External)** | Scope complete ([EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md)); third-party assessment not yet performed |
| 18 | Hosted prod cloud infra & ops | **PENDING (Infra)** | Runbook complete ([PRODUCTION_DEPLOYMENT_RUNBOOK.md](../docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)); TLS/WAF, `COOKIE_SECURE=true`, managed secrets, backups/restore drill, alerting, non-EOL `nginxinc/nginx-unprivileged:8080` migration pending |
