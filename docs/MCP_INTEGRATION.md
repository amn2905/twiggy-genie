# Twiggy Genie — Remote MCP Integration Guide

## 1. Request & Security Flow

```text
External MCP Client / MCP Inspector / Cursor / Genie Agent
    |
    |  POST /mcp  (Streamable HTTP)
    |  Authorization: Bearer tg_mcp_...
    v
Twiggy MCP Server (port 8001, zero direct DB access)
    |
    |  1. POST /internal/auth/resolve-mcp-token
    |     X-Internal-Service-Secret: <secret>
    v
Twiggy Commerce API (port 8000) ---> PostgreSQL 18.6
    |
    |  2. Resolved Principal (user_id, diet, allergens, city, default_budget)
    v
MCP Tool Handler (stateless, request-scoped ContextVar)
    |
    |  3. Authenticated HTTP request with user's Bearer token
    v
Twiggy Commerce API Business Logic & Central Guardrails Engine
```

## 2. Stateless Per-Request Authentication

- `mcp-server` uses `FastMCP(..., stateless_http=True, streamable_http_path="/mcp")`.
- Every HTTP request to `/mcp` is re-validated against `commerce-api` `/internal/auth/resolve-mcp-token`.
- Revoked or expired tokens fail immediately with HTTP `401` and structured JSON (`TOKEN_REVOKED`, `TOKEN_EXPIRED`, `INVALID_TOKEN`, `AUTHENTICATION_REQUIRED`).
- No `user_id` parameter exists on any MCP tool; cross-user cart, confirmation, and order access is impossible through tool arguments.

## 3. Dual Approval & Confirmation Security Over MCP

1. Call `preview_order` → Commerce API generates a single-use expiring `confirmation_id` (only SHA-256 hash stored in DB).
2. If `requires_budget_override` is `true` (order exceeds `default_budget`) or `requires_high_value_confirm` is `true` (order exceeds `₹2,000`), `place_order` returns a structured refusal (`BUDGET_APPROVAL_REQUIRED` / `HIGH_VALUE_APPROVAL_REQUIRED`).
3. The authenticated user must explicitly approve each required gate via the Commerce API endpoints:
   - `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override`
   - `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value`
4. Only after all required server-side approvals exist does `place_order(confirmation_id)` succeed and atomically consume the confirmation ID.

## 4. Canonical MCP Error Codes

| Code | Cause |
| --- | --- |
| `AUTHENTICATION_REQUIRED` | Missing `Authorization` header |
| `INVALID_TOKEN` | Malformed, unknown, or wrong-scheme token |
| `TOKEN_EXPIRED` | Token past `expires_at` |
| `TOKEN_REVOKED` | Token revoked by user |
| `RESTAURANT_NOT_FOUND` / `RESTAURANT_CLOSED` | Unknown ID or `is_open = false` |
| `DISH_NOT_FOUND` / `DISH_UNAVAILABLE` | Unknown dish or `is_available = false` |
| `DIETARY_RESTRICTION` / `DIETARY_DATA_UNKNOWN` | Violates user diet or missing `veg_type`/`jain_friendly` |
| `ALLERGEN_VIOLATION` / `ALLERGEN_DATA_UNKNOWN` | Contains user allergen or missing/non-array allergen metadata |
| `CART_RESTAURANT_CONFLICT` | Attempted to add dish from a second restaurant |
| `BUDGET_APPROVAL_REQUIRED` | Total exceeds saved `default_budget` without approval |
| `HIGH_VALUE_APPROVAL_REQUIRED` | Total exceeds `₹2,000` without independent approval |
| `CONFIRMATION_REQUIRED` / `CONFIRMATION_EXPIRED` / `CONFIRMATION_ALREADY_USED` | Missing, expired, or replayed confirmation ID |
| `CART_MODIFIED` | Cart contents or prices changed after preview |
| `ORDER_NOT_FOUND` / `ORDER_CANNOT_BE_CANCELLED` | Missing/other-user order or already `OUT_FOR_DELIVERY`/`DELIVERED`/`CANCELLED` |

## 5. External Client Quickstart

### Connection Details
- **Transport:** Streamable HTTP (`stateless_http=True`, MCP Python SDK `1.30.0`, protocol `2025-11-25`)
- **Endpoints:** `http://localhost:8001/mcp` (local dev stack) · `http://127.0.0.1:8201/mcp` (isolated QA stack)
- **Health / Readiness:** `GET /health` · `GET /ready`
- **Authentication:** `Authorization: Bearer <YOUR_MCP_TOKEN>` required on every `/mcp` request
- **DNS Rebinding Protection:** Enabled by default (`MCP_ALLOWED_HOSTS`); add your public hostname when deploying

### Obtaining a Disposable QA Token
1. Automated / isolated evaluation user: `POST http://localhost:8000/api/eval/token` (or `:8200` on QA stack) with `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`.
2. Registered user: Log in via `POST /api/auth/login`, then `POST /api/auth/mcp-tokens` with your session JWT. Copy the `tg_mcp_*` token once (only its SHA-256 hash is stored). Rotate or revoke via `DELETE /api/auth/mcp-tokens/{token_id}`.

### MCP Inspector (`@modelcontextprotocol/inspector@2.21.0`)
- **Prerequisites:** Node.js `^22.23.4 || ^24.22.1 || >=26.12.1` (if your host runs Node 20, run Inspector inside `node:22-alpine` without altering global Node).
- **Web UI launch:** `npx -y @modelcontextprotocol/inspector@2.21.0`
  1. Click **Add Servers → Add manually…**.
  2. Set **Server ID** (e.g. `twiggy-genie-qa`), **Transport** = `Streamable HTTP`, **URL** = `http://localhost:8001/mcp` (or `http://qa-mcp-server:8001/mcp` from Docker network).
  3. Click **Settings → Custom Headers → + Add Header** and add `Authorization` = `Bearer <YOUR_MCP_TOKEN>` (kept in session memory / OS keychain; never commit or screenshot).
  4. Toggle **Connect**, confirm `● Connected` and `MCP 2025-11-25`, open the **Tools** tab to inspect all 8 typed tools, and execute calls safely against disposable QA accounts.
  *(Note: If connecting directly from a browser without Inspector's proxy, ensure `http://localhost:6274` is in `MCP_CORS_ORIGINS`; `docker-compose.qa.yml` omits `6274` by default.)*
- **CLI mode:**
  ```powershell
  npx -y @modelcontextprotocol/inspector@2.21.0 --cli http://localhost:8001/mcp --transport http --header "Authorization: Bearer $env:TWIGGY_QA_MCP_TOKEN" --method tools/list
  ```

### Cursor (`.cursor/mcp.json` or `~/.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8001/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TWIGGY_QA_MCP_TOKEN}"
      }
    }
  }
}
```
- Never hardcode a real token in a tracked `.cursor/mcp.json` file; export `TWIGGY_QA_MCP_TOKEN` in your environment (GUI desktop launchers may require setting a User environment variable or launching Cursor from a shell where it is exported).
- *Compatibility status:* Protocol `2025-11-25` and Streamable HTTP headers are verified via MCP Inspector v2.21.0; interactive Cursor desktop execution remains pending on a host with Cursor installed (see [cursor_mcp_report.md](../qa/results/external_mcp_acceptance/cursor_mcp_report.md)).

### Security Notes
- **User isolation:** Every tool resolves identity exclusively from the Bearer token (`ContextVar`); no `user_id` parameter is accepted.
- **Confirmation-ID lifecycle:** `place_order` requires an unexpired, single-use `confirmation_id` from `preview_order` (SHA-256 stored server-side). Missing, invalid, expired, cross-user, cart-modified, and replayed confirmation IDs are all rejected. Never call `place_order` without displaying the preview and obtaining explicit user approval (plus independent budget-override and `> ₹2,000` high-value approvals when required).
- **Verified example sequence:**
  - `search_restaurants({"city": "Bengaluru", "max_delivery_eta": 35})`
  - `get_menu({"restaurant_id": "R001", "exclude_allergens": ["peanut"]})`
  - `add_to_cart({"dish_id": "D0001", "quantity": 1})`
  - `view_cart({})`
  - `preview_order({})`
  - *(User confirms explicitly; approve budget override and/or > ₹2,000 if required)*
  - `place_order({"confirmation_id": "<from preview_order>"})`
  - `track_order({"order_id": "<from place_order>"})`
  - `cancel_order({"order_id": "<from place_order>", "reason": "Changed mind"})`
