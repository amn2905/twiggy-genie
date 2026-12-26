# Twiggy Genie — Final Pre-Production QA Report

- **Date:** `2026-12-26`
- **Baseline Commit:** `12d646e`
- **Isolated QA Environment:** `docker-compose.qa.yml` (`twiggy-genie-qa`, PostgreSQL `18.6`, DB `twiggy_genie_qa`, ports `5434/8200/8201/8202/5175`)
- **Public Deployment Performed:** **NO**
- **Final Status:** **`NOT READY FOR PRODUCTION`**

## 1. Executive Summary

All core backend, MCP, database, group-order, weather, security, adversarial, recovery, frontend browser, responsive, and automated DOM accessibility suites **passed with zero failures after fixing 15 confirmed defects** (including 1 `CRITICAL` and 3 `HIGH` security/correctness issues).

However, per the strict Production Readiness Gate, the verdict is **`NOT READY FOR PRODUCTION`** because:
1. **Manual voice hardware QA (`Gate 9`) is incomplete** — automated headless Chromium probes ran (`2` `en-IN`, `0` `hi-IN` voices), but physical microphone/speaker testing across desktop/mobile hardware has not been executed by a human.
2. **Current-commit full 40-intent LLM evaluation (`Gate 15`) is quota-limited** — a bounded live Groq rerun (`intents 1–6`) returned `3 PASS / 0 FAIL / 0 PARTIAL / 3 BLOCKED (PROVIDER_RATE_LIMITED)` with `0` committed safety violations; intents `7–40` were not re-run to avoid exhausting Groq's `8,000 TPM` / `100 RPD` free tier. The pre-hardening `40/40` baseline remains strictly separate.
3. **Production dependency & ops hardening (`Gate 18`) remain open** — `zod <4.6.6` HIGH prod advisory (`GHSA-mrhx-c7xc-m3w5`, SemVer-major fix `4.6.7`), Open-Meteo non-commercial terms, Redis-backed distributed rate limiting, `HttpOnly` cookie session hardening, TLS/WAF, secret manager, and external pentesting.

## 2. Verified Test Summary (Actual Executed Runs)

| Domain | Suite / Evidence | Result |
| --- | --- | --- |
| Static & Build | `compileall`, `tsc --noEmit`, `vite build`, `docker compose config` (dev/eval/qa) | PASS (`exit 0`; CSS minify & chunk-size warnings documented) |
| DB & Migrations | Fresh `base → head → repeat → downgrade → head` (`public` + `genie`), double seed | PASS (`120` restaurants, `3,000` dishes, `0` dupes/orphans/bad prices, `17` `public` / `5` `genie` tables) |
| Commerce API | `pytest` (`twiggy_genie_qa_test`) + live QA (`api_results.json`) | **39/39** pytest + **15/15** live QA PASS |
| MCP Server | Unit + E2E + live official SDK (`mcp_results.json`, protocol `2025-11-25`) | **4/4** unit + **5/5** E2E + **16/16** live SDK PASS |
| Genie AI Agent | Unit + E2E + live gates/Hinglish (`agent_results.json`) | **14/14** unit + **2/2** E2E + **4/4** executed checks PASS (`1` Groq `429` fail-fast recorded honestly) |
| Security & Adversarial | `security_results.json` + `eval_adversarial/adversarial_report.json` | **18/18** live security + **19/19** adversarial PASS (`0` real secret leaks) |
| Group Ordering | `group_order_results.json` (3+ users, safety floor, SSE `group.revoked`, dual approvals) | **12/12** PASS |
| Weather & Suggestions | `weather_results.json` (live Open-Meteo `24.9°C`, cache, unknown city, fault tests) | **5/5** PASS |
| Frontend & Vitest | `npm --prefix web run test` + Playwright `qa_comprehensive.spec.ts` | **16/16** Vitest + **19/19** Playwright PASS |
| Responsive & A11y | `35` route × viewport checks + `11` routes DOM a11y (`accessibility_results.json`) | **35/35** clean (`0 px` overflow) + **11/11** clean (`0` issues) |
| Performance (Local) | `performance_results.json` (`1 / 5 / 10 / 25` concurrent users) | **20/20** scenarios (`0` errors, `0` timeouts; up to `194.52 rps`) |
| Reliability & Recovery | Stop `qa-mcp-server` → `503` degraded; restart → `200` recovered | PASS (`120 \| 3000 \| 7` intact before/after) |
| Evaluation Framework | `evaluations/tests/test_eval_framework.py` | **4/4** PASS |
| Official Intents (Live QA) | `evaluation_results.json` (intents `1–6`, `retries=0`) | **3 PASS, 0 FAIL, 0 PARTIAL, 3 BLOCKED (429)**; `34` not run; `0` violations |
| Dev DB Integrity | `twiggy_genie` read-only SQL before & after QA | **UNTOUCHED** (`120 \| 3000 \| 1 \| 0`) |

## 3. Defects Fixed vs Open

See [BUG_REPORT.md](BUG_REPORT.md) for full details:
- **Fixed (`15`):** `QA-001` (`CRITICAL`: MCP token blocked from `PATCH /api/profile`), `QA-002` (`HIGH`: `mcp:read`/`mcp:order` scopes enforced), `QA-003` (`HIGH`: evicted group guest SSE revoked), `QA-004` (`HIGH`: live approval revalidation + strict `CHECKOUT_PENDING`), `QA-005`–`QA-009` & `QA-016` (`MEDIUM`: group join safety floor, weather validation, voice `stt_confidence=None` fail-closed, XML tag-breakout escaping, Hinglish decline card clearing, tablet `768px` header overflow), `QA-011`–`QA-014` & `QA-017` (`LOW`: log scrubbing, dummy Argon2id verify, `assert`→`AppError`, clipboard error handling, auth `<h1>`).
- **Open (`2`):** `QA-010` (`MEDIUM`: `npm audit` `zod` prod + dev advisories) and `QA-015` (`LOW`: `web/tsconfig.tsbuildinfo` tracked, stale docstrings, unused `AGENT_MAX_TOOL_STEPS`, Tailwind `-\s` warning, bundle size `933.66 kB`, default `Asia/Kolkata` timezone).

## 4. Next Steps to Reach Production Readiness

1. Complete manual microphone/speaker & Hindi voice-pack QA on Chrome, Edge, Android, and iOS.
2. Re-run the full 40-intent evaluation (and live-LLM adversarial prompts) on a higher-tier LLM key without `8,000 TPM` / `100 RPD` caps.
3. Upgrade `zod` (v3 → v4) and plan major bumps for `vitest`/`jsdom`; resolve `QA-015` hygiene items.
4. Before commercial deployment: add Redis-backed rate limiting, `HttpOnly; SameSite` cookies, TLS/WAF, secret manager rotation, centralized observability, Open-Meteo commercial plan or self-hosting, and an external security assessment.
