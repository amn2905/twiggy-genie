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

1. Obtain a token via `POST http://localhost:8000/api/eval/token` (fresh evaluation user) or `POST /api/auth/mcp-tokens` (registered user JWT).
2. Point any Streamable HTTP MCP client at `http://localhost:8001/mcp` with header `Authorization: Bearer <TOKEN>`.
3. Example sequence:
   - `search_restaurants({"city": "Bengaluru", "max_delivery_eta": 35})`
   - `get_menu({"restaurant_id": "R001", "exclude_allergens": ["peanut"]})`
   - `add_to_cart({"dish_id": "D0001", "quantity": 1})`
   - `view_cart({})`
   - `preview_order({})`
   - *(User confirms explicitly; approve budget override and/or > ₹2,000 if required)*
   - `place_order({"confirmation_id": "<from preview_order>"})`
   - `track_order({"order_id": "<from place_order>"})`
   - `cancel_order({"order_id": "<from place_order>", "reason": "Changed mind"})`
