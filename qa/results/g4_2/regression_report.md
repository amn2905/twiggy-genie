# Twiggy Genie — G4.2 Phase 3: Full Application Regression Report

All deterministic regressions ran against the isolated QA stack (`twiggy_genie_qa` / `twiggy_genie_qa_test`, `qa-redis`), **zero** LLM API quota consumed.

| Suite | Command / Target | Passed | Failed | Skipped | Blocked | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **Commerce API** | `pytest tests` (`RATE_LIMIT_ENABLED=false` + standalone prod validator `true`) | `54` | `0` | `0` | `0` | **PASS** |
| **MCP Server** | `pytest tests` (unit + live Streamable HTTP E2E + `15` prod validator tests) | `24` | `0` | `0` | `0` | **PASS** |
| **Genie Agent** | `pytest tests` (unit + G2 + NLU/voice + `16` prod validator tests) | `38` | `0` | `4` *(E2E/live-LLM env unset)* | `0` | **PASS** *(unit/validator)* |
| **Eval Classifier** | `pytest evaluations/tests/test_error_classification.py` | `16` | `0` | `0` | `0` | **PASS** |
| **External MCP** | `verify_external_mcp.py` (`protocol=2025-11-25`, `8/8` schemas) | `13` checks | `0` | `0` | `0` | **PASS** |
| **Adversarial Safety** | `python -m evaluations.run_adversarial` | `19` | `0` | `0` | `0` | **PASS** |
| **G2 Preference Memory** | `python evaluations/run_preferences_eval.py` | `12` | `0` | `0` | `0` | **PASS** |
| **G3 Live Order Tracking** | `python evaluations/run_order_tracking_eval.py` | `12` | `0` | `0` | `0` | **PASS** |
| **Distributed 2-Instance SSE** | G4.1 `verify_two_api_sse.py` (reused; zero backend SSE code changes in G4.2) | `10` checks | `0` | `0` | `0` | **PASS** |
| **Frontend Unit & Build** | `tsc --noEmit` + `vitest run` + `vite build` | `30` (`9` files) | `0` | `0` | `0` | **PASS** |

## Architecture Invariants Verified

- **Frontend → Commerce API** (and Nginx same-origin `/api/` & `/api/genie/` proxy with `proxy_buffering off`): verified.
- **Genie Agent → MCP Server (`/mcp`) → Commerce API → PostgreSQL**: verified; exact 8 MCP tool names & schemas preserved (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- **Frontend never connects directly to PostgreSQL or MCP**: verified in Playwright network listener.
- **MCP never queries PostgreSQL directly**: verified (zero DB driver/session code; token introspection via `/internal/auth/resolve-mcp-token`).
- **Redis shared coordination**: rate limiting, Pub/Sub live SSE wakeup (`delivery_ms=12.35` in G4.2 G3 eval), and TTL-leased distributed SSE connection limits (`cap=10, over=429, recovered=200`).

Evidence: `qa/results/g4_2/adversarial/adversarial_report.json`, `qa/results/g4_2/preferences/report.md`, `qa/results/g4_2/order_tracking/report.md`, and `qa/results/g4_1/two_instance_sse.json`.
