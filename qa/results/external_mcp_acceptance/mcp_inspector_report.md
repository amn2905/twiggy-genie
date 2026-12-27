# Twiggy Genie — MCP Inspector Interoperability Report

- **Date:** `2026-12-27`
- **Client:** Official `@modelcontextprotocol/inspector@2.21.0` (isolated `node:22-alpine`, Node `v22.24.0`; host Node `v20.20.0` untouched)
- **MCP Server Commit:** `b741fec` (`Twiggy MCP Server` v`0.3.0`, MCP Python SDK `1.30.0`)
- **Endpoint & Transport:** `http://qa-mcp-server:8001/mcp` (`127.0.0.1:8201/mcp` on host) — **Streamable HTTP** (`stateless_http=True`)
- **Negotiated Protocol Version:** **`2025-11-25`**
- **Database:** Isolated QA database `twiggy_genie_qa` (dev DB `twiggy_genie` untouched)
- **Overall Result:** **`PASS`** (both official Inspector CLI **`12/12 PASS`** and interactive Inspector Web UI **`PASS`**, zero raw tokens exposed in DOM/logs/screenshots)

## 1. Interactive MCP Inspector Web UI Verification

Executed in headless Chromium against the real `@modelcontextprotocol/inspector@2.21.0` Web UI (`http://localhost:6274`, bound to loopback only, in-memory ephemeral secret store).

| Test Case | Expected | Actual | Status | Evidence |
| --- | --- | --- | --- | --- |
| Launch Inspector v2.21.0 | UI loads cleanly on Node `22.24.0` | Loaded `MCP Inspector v2.21.0` | **PASS** | `inspector_ui_results.json` |
| Configure Streamable HTTP + Bearer header | `twiggy-genie-qa` connects w/ `Authorization: Bearer` via Settings → Custom Headers | `● Connected`, `MCP 2025-11-25`, `Twiggy MCP Server`, `NOTIFICATIONS/INITIALIZED` + `TOOLS/LIST 265ms OK` | **PASS** | [mcp_inspector_connected.png](mcp_inspector_connected.png) |
| Discover all 8 tools | Exact 8 tools listed in UI | `Tools (8)`: `add_to_cart`, `cancel_order`, `get_menu`, `place_order`, `preview_order`, `search_restaurants`, `track_order`, `view_cart` (`TOOLS/LIST 156ms OK`) | **PASS** | [mcp_inspector_tools.png](mcp_inspector_tools.png) |
| Inspect typed schema form & execute `search_restaurants` | Form renders typed params & executes successfully | Rendered `City`, `Cuisine`, `Diet`, `Max Price`, `Min Rating`, `Max Delivery Eta`, `Is Open`, `Limit`; `TOOLS/CALL search_restaurants 293ms OK` | **PASS** | [mcp_inspector_search_result.png](mcp_inspector_search_result.png) |
| No raw bearer token in DOM / screenshots | `0` token occurrences | Verified `raw_token_exposed_in_dom: false` + visual review of all 3 PNGs | **PASS** | All 3 screenshots |

## 2. Official MCP Inspector CLI Verification (`@modelcontextprotocol/inspector@2.21.0 --cli`)

All 12 end-to-end CLI checks passed against `http://qa-mcp-server:8001/mcp` (`--transport http --header "Authorization: Bearer $QA_MCP_TOKEN"`):

| Step | Result | Detail |
| --- | --- | --- |
| `tools/list` | **PASS** | `count=8, inputSchema=8/8, outputSchema=8/8` |
| `search_restaurants` | **PASS** | `total_matches=18` |
| `get_menu` (`R001`) | **PASS** | `total_dishes=22` |
| `get_menu` invalid (`R9999`) | **PASS** | Controlled rejection |
| `add_to_cart` (`D0001`, qty `1`) | **PASS** | `final_total_inr=378` |
| `view_cart` | **PASS** | `items=1, final_total_inr=378` |
| `preview_order` | **PASS** | `final_total_inr=378, eta=31, conf_issued=true` |
| `place_order` invalid confirmation | **PASS** | Rejected (`CONFIRMATION_NOT_FOUND`) |
| `place_order` valid confirmation | **PASS** | `status=PLACED, order_number=TWG-20261227-00E181BE` |
| `place_order` replay confirmation | **PASS** | Rejected (`CONFIRMATION_ALREADY_USED`) |
| `track_order` | **PASS** | `current_status=PLACED` |
| `cancel_order` | **PASS** | `status=CANCELLED` |

Raw JSON: [inspector_cli_summary.json](inspector_cli_summary.json) · [inspector_ui_results.json](inspector_ui_results.json)

## 3. Protocol, Auth, Isolation & Transaction Safety Suite (`30/30 PASS`, `8/8` Schemas)

See companion machine-readable artifacts (all disposable QA users cleaned up; `0` token/confirmation leaks in `twiggy-qa-mcp-server` logs):
- [protocol_test_results.json](protocol_test_results.json)
- [tool_schema_validation.json](tool_schema_validation.json)
- [authentication_test_results.json](authentication_test_results.json)
- [multi_user_isolation_results.json](multi_user_isolation_results.json)
- [transaction_safety_results.json](transaction_safety_results.json)

## 4. Minor Observations (Non-Blocking)
- `docker-compose.qa.yml` sets `MCP_CORS_ORIGINS` without `http://localhost:6274` (Inspector proxy mode works seamlessly; add `6274` if connecting directly from browser without proxy).
- `track_order` and `cancel_order` rely on upstream FastAPI UUID validation (`422`) rather than a client-side UUID regex pattern (path traversal `../../health` was safely rejected).
- `preview_order.required_next_steps` includes the approval URL containing `confirmation_id` for the owning authenticated client (expected for external clients; `genie-agent` scrubs `tg_conf_*` everywhere).
