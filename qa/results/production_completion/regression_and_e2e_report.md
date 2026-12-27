# Regression & End-to-End Test Report

- **Audit date:** `2026-12-27`
- **Environment:** Isolated QA stack (`twiggy_genie_qa` / `twiggy_genie_qa_test`, `qa-redis`, `QA_ORDER_SIM_ENABLED=true`, rebuilt final images)
- **Status:** **PASS** *(deterministic & live-local suites; live LLM smoke blocked by Gemini HTTP `429`).*

| Suite | Passed | Failed | Skipped | Blocked | Result | Notes / Evidence |
| --- | ---: | ---: | ---: | ---: | :---: | --- |
| **Commerce API (`pytest`)** | `80` | `0` | `0` | `0` | **PASS** | `79` w/ `RL=false` + `1/1` cookie/CSRF/prod-validator w/ `RL=true`; includes **`26/26`** new `test_production_validator.py` |
| **MCP Server (`pytest`)** | `24` | `0` | `0` | `0` | **PASS** | `4` unit + `15` prod validator + **`5/5`** live Streamable HTTP E2E (`4.83s`) |
| **Genie Agent (`pytest`)** | `38` | `0` | `3` | `1`\* | **PASS** *(live LLM `BLOCKED`)* | `16/16` isolated validator + `22` unit/NLU/pref/security; `3` env-gated E2E skipped; \*`test_llm_live.py` failed closed on Gemini HTTP `429` |
| **Eval Classifier (`pytest`)** | `16` | `0` | `0` | `0` | **PASS** | `evaluations/tests/test_error_classification.py` (`1.20s`) |
| **Adversarial Safety** | `19` | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/adversarial/adversarial_report.json` |
| **G2 Preference Memory** | `12` | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/preferences/` |
| **G3 Live Order Tracking** | `12` | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/order_tracking/` (`Redis Pub/Sub delivery_ms=7.2 ms`, `cap=10 -> 429 -> 200`) |
| **Distributed 2-Instance SSE** | `10` | `0` | `0` | `0` | **PASS** | Reused G4.1 `qa/results/g4_1/two_instance_sse.json` (unchanged backend SSE code) |
| **Frontend (`tsc`, Vitest, `vite build`)** | `30` | `0` | `0` | `0` | **PASS** | `9/9` test files, `vite build` clean in `9.86s` (`0` source maps); no ESLint script present |
| **Playwright `g4_2_validation.spec.ts`** | `16` | `0` | `0` | `0` | **PASS** | `22.2s`, `0` `401`s, `1` expected replay `409`, 4 viewports (`1280×720`, `1366×768`, `1440×900`, `390×844`), desktop & mobile toast settle, mobile placeholder unclipped, SSE proxy `200` + offline reconnect → `Completed` (`qa/results/production_completion/browser/`) |

**Notes / Limitations:** Initial concurrent `test_mcp_e2e.py` overlapped with the `25`-thread burst load test (`503`/timeout) and passed `5/5` cleanly once isolated. Playwright coverage of group-order room UI and live chat remains backed by `commerce-api` (`test_groups_and_suggestions.py`), `G2`/`G3` evals, and prior G4 specs (not duplicated here).
