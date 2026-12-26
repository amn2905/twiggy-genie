# Twiggy Genie — Pre-Production QA Test Plan

## 1. Isolation Policy

- **QA Compose Project:** `twiggy-genie-qa` ([docker-compose.qa.yml](../docker-compose.qa.yml))
- **QA Database:** `twiggy_genie_qa` (volume `twiggy_qa_pgdata`, port `5434`)
- **QA Service Ports:** Commerce API `8200`, MCP Server `8201`, Genie Agent `8202`, Web App `5175`
- **Dev & Eval Protection:** Never touch `twiggy_genie` (`5432`) or `twiggy_genie_eval` (`5433`), never delete existing Docker volumes, and verify `current_database() == 'twiggy_genie_qa'` before every destructive test script.
- **No Public Deployment:** All verification remains local.

## 2. Test Domains & Execution Matrix

| Domain | Method | Live Dependency |
| --- | --- | --- |
| Static & Dependency Audit | `compileall`, `tsc`, `vite build`, `npm audit`, secret scan | None (Executed) |
| Source Security Audit & Fixes | Code inspection + targeted fixes + regression unit tests | None (Executed + Docker pytest) |
| Database, Migrations & Dataset | Fresh `base → head` (`public` + `genie`), downgrade/re-upgrade check, double-seed idempotency, 120/3,000 integrity SQL | Docker Postgres 18.6 (`twiggy_genie_qa`) |
| Commerce API Functional & Security | Existing 35 pytest + new QA regression tests (auth, JWT revocation, MCP scopes, `PATCH /api/profile` rejection for MCP tokens, cart, dual approvals, orders, simulator) | `twiggy_genie_qa` |
| MCP Server Contract & Isolation | Official MCP Python SDK client (`streamablehttp_client`), exact 8 tools, cross-user isolation, scope enforcement, `/mcp/approvals/*`, `/mcp/cart-actions/*`, DNS rebinding | `qa-mcp-server` + `qa-commerce-api` |
| Genie AI Agent & Groq Live | Unit tests + mocked E2E + controlled live Groq tests (`openai/gpt-oss-120b`): NLU paraphrases, Hinglish/Hindi, context follow-ups, confirmation gate, prompt injection | `qa-genie-agent` + Groq quota |
| Voice STT/TTS & Hinglish | Unit normalization + browser Web Speech/SpeechSynthesis probes (note: physical mic/speaker hardware must be verified manually by a human) | Browser + human hardware |
| Group Ordering (3+ Participants) | Host + authenticated member + guest via `#invite=`, per-member diet/allergen enforcement, SSE eviction check, lock, dual approvals, single consolidated order | `qa-commerce-api` + `qa-web` |
| Weather & Contextual Suggestions | Live Open-Meteo call + mocked timeout/429/5xx/malformed/NaN/stale/cache tests + meal period & timezone checks | `qa-commerce-api` + Open-Meteo |
| Frontend Playwright E2E, Responsive & A11y | Public/auth routes, 5 viewports (`1440×900`, `1280×800`, `768×1024`, `390×844`, `360×800`), keyboard/focus/labels/contrast, XSS/storage checks | `qa-web` (`:5175`) + Chromium |
| Security & Adversarial Suite | `evaluations.run_adversarial` + prompt-injection breakout + cross-user + transaction replay/concurrency + secret scans | `twiggy_genie_qa` |
| Bounded Performance & Load | 1 / 5 / 10 / 25 concurrent users on backend/MCP/weather/group endpoints (avoid uncontrolled Groq free-tier drain) | `qa-*` stack |
| Reliability & Recovery | Container restart persistence, MCP/API/weather outage simulation, client SSE disconnect, rate-limit fail-fast | `qa-*` stack |
| Official 40-Intent Evaluation | `evaluations.run_eval` against `twiggy_genie_qa` preserving historical `40/40` baseline separately | `qa-*` + Groq quota |

## 3. Severity Definitions

- **CRITICAL:** Unauthorized order placement, accepted allergen violation, cross-user data access, exposed real secret, confirmation bypass, MCP-token guardrail bypass.
- **HIGH:** Broken checkout, broken auth, group isolation failure, corrupted order records, persistent crashes.
- **MEDIUM:** Broken filters, incorrect recommendations, context drift, UI/security hardening gaps.
- **LOW:** Cosmetic issues, stale docs, minor warnings, build-chunk sizing.

## 4. Production Readiness Gate

Status must be `NOT READY FOR PRODUCTION` if any `CRITICAL` or `HIGH` issue remains unverified/open, or if mandatory gates (live DB/MCP/browser/hardware voice verification) remain incomplete.
