# Regression & End-to-End Test Report

- **Audit date:** `2026-12-27`
- **Base commit:** `d9db22f` (+ uncommitted closure fixes)
- **Environment:** Isolated QA stack (`twiggy_genie_qa` / `twiggy_genie_qa_test`, `qa-redis`, `QA_ORDER_SIM_ENABLED=true`, rebuilt final images)
- **Status:** **PASS** *(all deterministic & live-local suites green; live LLM smoke confirmed `BLOCKED` by Gemini HTTP `429`).*

| Suite | Passed | Failed | Skipped | Blocked | Result | Evidence / Notes |
| --- | ---: | ---: | ---: | ---: | :---: | --- |
| **Commerce API (`pytest`)** | **`84`** | `0` | `0` | `0` | **PASS** | `79` w/ `RL=false` & `REDIS_URL` (`34.31s`) + `5/5` `test_qa_security_regressions.py` w/ `RL=true` (`4.69s`); includes **`4/4` new `test_performance_guards.py`** & **`26/26` `test_production_validator.py`** |
| **MCP Server (`pytest`)** | **`24`** | `0` | `0` | `0` | **PASS** | `19` unit/validator (`0.79s`) + **`5/5`** isolated live Streamable HTTP E2E (`3.11s`, `E2E_MCP_URL` / `E2E_COMMERCE_API_URL`) |
| **Genie Agent (`pytest`)** | **`38`** | `0` | `3` | `1`\* | **PASS** *(live LLM `BLOCKED`)* | `38` deterministic pass (`1.64s`), `3` env-gated E2E skipped; \*`test_llm_live.py` failed closed on Gemini HTTP `429` (`LLM_RATE_LIMITED`) |
| **Eval Classifier (`pytest`)** | **`16`** | `0` | `0` | `0` | **PASS** | `evaluations/tests/test_error_classification.py` (`0.52s`) |
| **Adversarial Safety** | **`19`** | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/adversarial/adversarial_report.json` |
| **G2 Preference Memory** | **`12`** | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/preferences/report.json` (`cross_del=404`, `ALLERGEN_VIOLATION`, `DIETARY_VIOLATION`, injection sanitized) |
| **G3 Live Order Tracking** | **`12`** | `0` | `0` | `0` | **PASS** | `qa/results/production_completion/order_tracking/report.json` (`cap=10 → 429 → 200`, `keepalive`×2, `Pub/Sub 6.06 ms`, `dups=0`) |
| **Distributed 2-Instance SSE** | `10` | `0` | `0` | `0` | **PASS** | Reused G4.1 `qa/results/g4_1/two_instance_sse.json` (plus `test_distributed_sse_limits.py` re-run live above) |
| **Frontend (`tsc`, Vitest)** | **`30`** | `0` | `0` | `0` | **PASS** | `tsc --noEmit` exit `0`, Vitest `9/9` files / `30/30` tests (`13.76s`) |
| **Playwright `g4_2_validation.spec.ts`** | **`16`** | `0` | `0` | `0` | **PASS** | `20.5s`, `0` `401`s, `1` expected replay `409`, 4 viewports, desktop & mobile toast settle, mobile placeholder unclipped, Nginx SSE proxy `200` + reconnect |

## Regression Caught & Fixed During This Closure Run
- First G3 re-run (`task-4187`) failed `G3-10`, `G3-11`, and `G3-12` (`recovered=429`) because unshielded `await anyio.to_thread.run_sync(order_event_broker.release_user_slot, ...)` in `_event_generator`'s `finally:` block was aborted on Starlette client-disconnect cancellation.
- Wrapped both `release_user_slot` calls in `commerce-api/app/api/routes/orders.py` with `anyio.CancelScope(shield=True)`, added `test_shielded_cancel_scope_releases_sse_slot`, rebuilt `qa-commerce-api` (`fbd44735...`), and re-verified G3 **`12/12 PASS`** + `commerce-api` **`84/84 PASS`**.

**Minor test-harness note:** `g4_2_validation.spec.ts` wrote its refreshed screenshots/JSON to `qa/results/g4_2_1/browser/` (hardcoded spec path) rather than `qa/results/production_completion/browser/`.
