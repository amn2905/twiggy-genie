# Twiggy Genie — Pre-Production QA Artifacts

Isolated pre-production quality assurance suite executed against `twiggy_genie_qa` (`docker-compose.qa.yml`, ports `5434/8200/8201/8202/5175`), leaving the development database (`twiggy_genie`, `120` restaurants / `3,000` dishes / `1` user / `0` orders) untouched.

## Documents

- [BASELINE_REPORT.md](BASELINE_REPORT.md) — Initial commit (`12d646e`) static audit, `npm audit`, secret scan, and pre-fix findings (`QA-001`–`QA-015`).
- [TEST_PLAN.md](TEST_PLAN.md) — Isolation policy, test matrix, severity rubric, and production readiness gate.
- [FINAL_QA_REPORT.md](FINAL_QA_REPORT.md) — Executive summary, verified results across every domain, and readiness decision.
- [BUG_REPORT.md](BUG_REPORT.md) — Complete defect log (`QA-001`–`QA-017`) with root causes, fixes, and regression tests.
- [SECURITY_AUDIT.md](SECURITY_AUDIT.md) — Auth, MCP scope, guardrails, group isolation, prompt-injection, secret scan, and open hardening items.
- [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) — Local bounded concurrency benchmarks (`1 / 5 / 10 / 25`), container memory, and Groq latency/token data.
- [ACCESSIBILITY_REPORT.md](ACCESSIBILITY_REPORT.md) — Automated DOM a11y checks (`11/11` routes) and responsive checks (`35/35` route × viewport pairs).
- [VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md) — Browser Speech API probe, Hinglish live test, and manual hardware checklist.
- [GROUP_ORDER_TEST_REPORT.md](GROUP_ORDER_TEST_REPORT.md) — 3+ participant lifecycle, safety floor, SSE eviction, and consolidated checkout.
- [WEATHER_TEST_REPORT.md](WEATHER_TEST_REPORT.md) — Live Open-Meteo, caching, fault injection, and non-commercial CC BY 4.0 terms.
- [PRODUCTION_READINESS_CHECKLIST.md](PRODUCTION_READINESS_CHECKLIST.md) — Gate-by-gate sign-off status.

## Machine-Readable Outputs (`qa/results/`)

`run_metadata.json`, `api_results.json`, `mcp_results.json`, `agent_results.json`, `frontend_results.json`, `accessibility_results.json`, `security_results.json`, `performance_results.json`, `group_order_results.json`, `voice_results.json`, `weather_results.json`, `evaluation_results.json`, plus `eval_adversarial/` and `eval_official/`.
