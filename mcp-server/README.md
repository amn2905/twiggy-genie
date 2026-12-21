# Twiggy MCP Server

Remote **Streamable HTTP** Model Context Protocol server built with the **official MCP Python SDK** (`FastMCP`, `stateless_http=True`), exposing **exactly eight** strongly typed tools at `/mcp` with per-user Bearer-token authentication.

It has **zero direct database access** and delegates all authentication resolution, catalog queries, guardrails, cart state, confirmation IDs, approvals, and order lifecycle operations to `commerce-api`.

## Endpoints

| Path | Method(s) | Auth | Purpose |
| --- | --- | --- | --- |
| `/mcp` | `POST`, `GET`, `DELETE`, `OPTIONS` | `Authorization: Bearer <token>` | Official MCP Streamable HTTP endpoint |
| `/health` | `GET` | Public | Service liveness check |
| `/ready` | `GET` | Public | Readiness check probing `commerce-api` `/health` |

## Authentication Flow

1. Client sends `Authorization: Bearer tg_mcp_...` on every `/mcp` request.
2. `McpAuthAndRequestMiddleware` extracts the token and calls `commerce-api`'s hidden internal endpoint `POST /internal/auth/resolve-mcp-token` using `X-Internal-Service-Secret`.
3. Invalid, expired, revoked, or missing tokens return HTTP `401` (`AUTHENTICATION_REQUIRED`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`) with `WWW-Authenticate: Bearer`.
4. Validated identity (`user_id`, `diet`, `allergens`, `city`, `default_budget`, `scopes`) is stored in a request-scoped `ContextVar` (reset in `finally:`) and forwarded over HTTPS/HTTP to `commerce-api`.
5. No tool accepts `user_id` or approval bypass flags as input arguments. Raw tokens and internal secrets are redacted from logs.

## Eight Exposed MCP Tools

1. `search_restaurants` — filters restaurants (`city`, `cuisine`, `diet`, `max_price`, `min_rating`, `max_delivery_eta`, `is_open`, `limit`); defaults to user's diet and open restaurants only.
2. `get_menu` — fetches dishes for `restaurant_id` (`max_price`, `diet`, `max_spice`, `exclude_allergens`); preserves `null`/unknown dietary and allergen metadata verbatim.
3. `add_to_cart` — validates restaurant open status, availability, diet, allergens, quantity (`1..50`), and single-restaurant cart rules inside `commerce-api`.
4. `view_cart` — returns active cart with live server-computed subtotal, delivery fee, service fee, payable total, ETA, and approval flags.
5. `preview_order` — revalidates cart and returns a backend-generated, expiring single-use `confirmation_id` plus explicit `required_next_steps` for any budget-override or `> INR 2,000` approvals.
6. `place_order` — requires `confirmation_id` and executes atomic checkout inside `commerce-api` (no approval booleans accepted).
7. `track_order` — returns user-scoped order status, item snapshots, and full status history timeline.
8. `cancel_order` — cancels eligible user-owned orders (before `OUT_FOR_DELIVERY`).

## Local Startup (Docker Compose)

From the repository root:

```powershell
docker compose up -d --build postgres commerce-api mcp-server
curl http://localhost:8001/health
curl http://localhost:8001/ready
```

## Obtaining a Bearer Token

- **Automated / evaluation user:** `POST http://localhost:8000/api/eval/token`
  ```json
  {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
  ```
  Returns `{"token": "tg_mcp_..."}`.
- **Normal registered user:** Log in via `POST /api/auth/login`, then call `POST /api/auth/mcp-tokens` with your session JWT (`{"label": "Cursor"}`). Copy the raw token once (only its SHA-256 hash is stored).

## Connecting External MCP Clients

### MCP Inspector

> **Node requirement:** `@modelcontextprotocol/inspector@2.20.0` requires Node `>=22.23.4` (`24.22.1+` / `26.12.1+`).

```powershell
npx @modelcontextprotocol/inspector
```
- **Transport Type:** `Streamable HTTP`
- **URL:** `http://localhost:8001/mcp`
- **Headers:** `Authorization: Bearer <YOUR_MCP_TOKEN>`

### Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8001/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_MCP_TOKEN"
      }
    }
  }
}
```

### Claude Desktop / Remote MCP Clients

For clients supporting remote Streamable HTTP URLs with custom headers, configure `url: "https://<your-mcp-host>/mcp"` and `Authorization: Bearer YOUR_MCP_TOKEN`. For desktop clients that only launch stdio servers locally, use a standard bridge such as `mcp-remote`:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8001/mcp",
        "--header",
        "Authorization: Bearer YOUR_MCP_TOKEN"
      ]
    }
  }
}
```

> **Production DNS Rebinding Protection:** When deploying to Render or another public hostname, set `MCP_ALLOWED_HOSTS=<your-service>.onrender.com` (and update `MCP_CORS_ORIGINS` as needed). Never disable `MCP_ENABLE_DNS_REBINDING_PROTECTION` unnecessarily in production.

## Running Automated Tests

Tests run against the live `commerce-api` container connected to the isolated `twiggy_genie_test` database (never modifying `twiggy_genie`). See [docs/MCP_INTEGRATION.md](../docs/MCP_INTEGRATION.md).
