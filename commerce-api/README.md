# Twiggy Commerce API (Phase 2)

Authoritative PostgreSQL-backed FastAPI service for Twiggy Genie.

> **Scope:** Phase 1 catalog & database foundation plus Phase 2 authentication, user profiles, MCP bearer-token management, competition `POST /api/eval/token`, central policy/guardrail engine, ETA-aware restaurant search, shopping cart, secure checkout preview & independent dual approvals, order lifecycle, and concurrency-safe order status simulator. MCP server (`mcp-server`), Genie AI agent (`genie-agent`), and frontend (`web`) are deferred to Phases 3–5.

## Migration History

- `0001_initial_schema` — 11 core tables (`users`, `user_profiles`, `mcp_tokens`, `restaurants`, `dishes`, `carts`, `cart_items`, `order_confirmations`, `orders`, `order_items`, `order_status_history`).
- `0002_phase2_auth_and_lifecycle` — adds `revoked_tokens` (genuine JWT logout revocation), `dishes.is_available`, `orders.status_updated_at`, and updates order status CHECK constraints to `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`.

## API Endpoints

### Health
- `GET /health`
- `GET /api/health/database`

### Authentication & Tokens
- `POST /api/auth/register` — atomically creates `users` + `user_profiles` (Argon2id hash) and issues a JWT.
- `POST /api/auth/login` — verifies email/password via Argon2id; rejects inactive accounts.
- `POST /api/auth/logout` — persists the JWT `jti` in `revoked_tokens` (subsequent calls return `401 TOKEN_REVOKED`).
- `GET /api/auth/me` — returns authenticated user + profile (session JWT required).
- `POST /api/auth/mcp-tokens` — issues an opaque `tg_mcp_*` bearer token (raw value returned ONCE; SHA-256 hash stored). Session JWT required.
- `GET /api/auth/mcp-tokens` — lists non-secret metadata for the user's tokens.
- `DELETE /api/auth/mcp-tokens/{token_id}` — revokes a user-owned token.
- `POST /internal/auth/resolve-mcp-token` — **internal-only** (`include_in_schema=False`), protected by constant-time `X-Internal-Service-Secret`. Never returns token hashes or password hashes.

### Competition Evaluation Token
- `POST /api/eval/token`
  - Input: `{"diet": "veg|jain|eggetarian|nonveg", "allergens": [...], "city": "...", "budget": 500}`
  - Response: `{"token": "tg_mcp_..."}` (exact shape)
  - Creates a **fresh isolated user + profile** on every call and stores only the SHA-256 hash in `mcp_tokens`.

### Profile
- `GET /api/profile` — JWT or MCP bearer token.
- `PATCH /api/profile` — updates name, phone, address, city, lat/lng, diet, allergens, default_budget. Changes apply immediately to guardrails.

### Catalog & Search (Phase 1 compatible + Phase 2 ETA/dietary filters)
- `GET /api/restaurants` — supports `city`, `cuisine`, `search`, `is_open`, `price_band`, `min_rating`, `veg_available`, `jain_available`, `max_dish_price`, `max_eta_minutes`, `diet`, `user_lat`, `user_lng`, pagination.
  - ETA formula: `prep_minutes + travel_minutes` (`coordinates`, `city_centroid_fallback` from verified v1 dataset centroids, or `default_fallback` without fabricating coordinates).
  - Ordering-oriented filters automatically exclude closed restaurants (`is_open = false`).
- `GET /api/restaurants/{restaurant_id}`
- `GET /api/restaurants/{restaurant_id}/menu` — supports `veg_type`, `jain_friendly`, `max_price`, `min_spice`, `max_spice`, conservative `exclude_allergens` (excludes SQL `NULL` and non-array JSONB).

### Shopping Cart (single active restaurant per user)
- `GET /api/cart`
- `POST /api/cart/items` — validates open status, availability, diet, allergens, quantity bounds (`1..50`), and single-restaurant cart rule.
- `PATCH /api/cart/items/{item_id}` — revalidates guardrails on quantity update.
- `DELETE /api/cart/items/{item_id}`
- `DELETE /api/cart`

Every cart mutation invalidates any pending `order_confirmations` linked to that cart.

### Checkout & Independent Dual Approvals
- `POST /api/checkout/preview` — revalidates every dish, computes authoritative totals and ETA, creates a single-use expiring confirmation (`CONFIRMATION_TTL_MINUTES`, default `5` min), stores only its SHA-256 hash.
- `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override` — records explicit server-side approval bound to `quoted_total` when total exceeds saved `default_budget`. Does **not** alter `user_profiles.default_budget`.
- `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value` — independent server-side confirmation when total exceeds `HIGH_VALUE_ORDER_THRESHOLD_INR` (default `₹2,000`).
- `POST /api/checkout/place-order` — atomic transaction locking confirmation, cart, restaurant, and dishes (`FOR UPDATE`). Revalidates fingerprint, live prices, open status, dish availability, diet, allergens, and **both** independent approvals when applicable. Client-supplied approval booleans are ignored.

### Orders & Simulator
- `GET /api/orders`
- `GET /api/orders/{order_id}` (strictly user-scoped)
- `POST /api/orders/{order_id}/cancel` (allowed in `PLACED`, `ACCEPTED`, `PREPARING`; rejected in `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`).

**Lifecycle:** `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` (or `CANCELLED` before `OUT_FOR_DELIVERY`).

**Simulator (`app/services/order_simulator.py`):**
- Uses `SELECT ... FOR UPDATE SKIP LOCKED` so multiple worker instances never double-advance an order.
- Never advances `CANCELLED` or `DELIVERED` orders.
- Configurable simulation delays via env (`ORDER_SIM_ENABLED`, `ORDER_SIM_POLL_SECONDS`, `ORDER_SIM_PLACED_TO_ACCEPTED_SECONDS`, `ORDER_SIM_ACCEPTED_TO_PREPARING_SECONDS`, `ORDER_SIM_PREPARING_TO_OUT_FOR_DELIVERY_SECONDS`, `ORDER_SIM_OUT_FOR_DELIVERY_TO_DELIVERED_SECONDS`). These are demo simulation timings, not real restaurant SLAs.

## Fee Policy

Authoritative integer-rupee breakdown computed exclusively on the server:
- `subtotal`: sum of live `dishes.price * quantity`
- `delivery_fee`: `BASE_DELIVERY_FEE_INR` (default `35` INR) when cart is non-empty
- `service_fee`: `SERVICE_FEE_INR` (default `0` INR; configurable via env)
- `total_amount`: `subtotal + delivery_fee + service_fee`

## Error Codes (Structured `{"error": {"code", "message", "request_id", "details"}}`)

| HTTP | Code | Meaning |
| --- | --- | --- |
| `400` | `CART_EMPTY`, `DELIVERY_ADDRESS_REQUIRED`, `APPROVAL_NOT_REQUIRED`, `QUANTITY_LIMIT_EXCEEDED` | Invalid state/request |
| `401` | `AUTH_REQUIRED`, `INVALID_CREDENTIALS`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `INVALID_INTERNAL_CREDENTIALS` | Auth failure |
| `403` | `ACCOUNT_INACTIVE`, `JWT_REQUIRED` | Forbidden |
| `404` | `RESTAURANT_NOT_FOUND`, `DISH_NOT_FOUND`, `CART_ITEM_NOT_FOUND`, `CONFIRMATION_NOT_FOUND`, `ORDER_NOT_FOUND`, `TOKEN_NOT_FOUND` | Missing or cross-user resource |
| `409` | `EMAIL_ALREADY_EXISTS`, `RESTAURANT_CLOSED`, `DISH_UNAVAILABLE`, `DIETARY_VIOLATION`, `DIETARY_DATA_UNKNOWN`, `ALLERGEN_VIOLATION`, `ALLERGEN_DATA_UNKNOWN`, `CART_RESTAURANT_CONFLICT`, `CONFIRMATION_ALREADY_USED`, `CONFIRMATION_INVALIDATED`, `CONFIRMATION_EXPIRED`, `CART_MODIFIED_AFTER_PREVIEW`, `BUDGET_OVERRIDE_REQUIRED`, `HIGH_VALUE_CONFIRMATION_REQUIRED`, `ORDER_ALREADY_CANCELLED`, `ORDER_NOT_CANCELLABLE` | Policy or state conflict |
| `422` | `VALIDATION_ERROR` | Request schema validation failure |
| `503` | `AUTH_NOT_CONFIGURED`, `INTERNAL_AUTH_NOT_CONFIGURED`, `DATABASE_ERROR` | Service unavailable / missing secret |

## Example API Flow (curl)

```bash
# 1. Competition eval token (fresh user + profile)
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'

# 2. Add safe dish to cart
curl -X POST http://localhost:8000/api/cart/items \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"dish_id":"D0001","quantity":1}'

# 3. Preview order -> returns single-use confirmation_id
curl -X POST http://localhost:8000/api/checkout/preview \
  -H "Authorization: Bearer <token>"

# 4. Place order using confirmation_id
curl -X POST http://localhost:8000/api/checkout/place-order \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"confirmation_id":"<confirmation_id>"}'
```
