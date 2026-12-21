# Twiggy Genie

AI-powered food ordering platform built with **three independently runnable backend services** (`commerce-api`, `mcp-server`, `genie-agent`), a standalone **React + Vite** web application (`web`), and **PostgreSQL 18.6** (Docker locally, Neon-compatible in production).

> **Current Status:** `postgres`, `commerce-api`, and `mcp-server` are implemented and verified (`32/32` Commerce API tests and `7/7` MCP unit + live Streamable HTTP E2E tests passing against isolated `twiggy_genie_test`). `genie-agent` and `web` have not been started yet.

## Services Overview

| Service | Port | Tech Stack | Status | Responsibility |
| --- | --- | --- | --- | --- |
| `postgres` | `5432` | PostgreSQL `18.6` (Docker) / Neon (Prod) | Running & healthy | Authoritative relational database (12 tables via Alembic) |
| `commerce-api` | `8000` | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Argon2id | Running & healthy | Auth, profiles, MCP/eval tokens, catalog, ETA search, guardrails, cart, checkout, approvals, orders, status simulator |
| `mcp-server` | `8001` | Official MCP Python SDK (`1.30.0`), Starlette, Streamable HTTP | Running & healthy | Remote `/mcp` endpoint exposing exact 8 typed tools with Bearer-token auth (zero direct DB access) |
| `genie-agent` | `8002` | FastAPI, OpenAI-compatible LLM adapter, MCP Python client | Planned | Streaming AI assistant consuming the same `/mcp` tools as external MCP clients |
| `web` | `5173` | React, Vite, TypeScript, Tailwind CSS, shadcn/ui | Planned | Standalone web app for browsing, cart, dual approvals, Genie chat, and live tracking |

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Service boundaries, security model, dual approval workflow, order lifecycle, and repository layout
- [commerce-api/README.md](commerce-api/README.md) — Commerce API endpoints, migrations, fee policy, error codes, and curl examples
- [mcp-server/README.md](mcp-server/README.md) — Remote Streamable HTTP MCP server (`/mcp`), 8 tools, and client configurations
- [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) — MCP authentication flow, approval security, canonical error codes, and quickstart
- [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md) — Verified analysis of `twiggy_genie_v1` (120 restaurants, 3,000 dishes, 40 intents, 8 prompt injections, 9 closed restaurants)
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — PostgreSQL schema (12 tables including `mcp_tokens` and `revoked_tokens`), constraints, indexes, and ER diagram
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — Detailed delivery and verification plan
- [.env.example](.env.example) — Environment variable template for local Compose and production deployments

## Quick Start (Docker Compose)

Ensure **Docker Desktop** is running, and place the extracted official dataset under `data/raw/twiggy_genie_v1/` (see [Dataset Placement](#dataset-placement)).

```powershell
# 1. Create local environment file (never commit .env)
Copy-Item .env.example .env
# Populate POSTGRES_PASSWORD, JWT_SECRET_KEY, and INTERNAL_SERVICE_SECRET in .env

# 2. Build and start PostgreSQL 18.6, Commerce API, and MCP Server
docker compose up -d --build postgres commerce-api mcp-server

# 3. Run Alembic database migrations (head: 0002_phase2_auth_and_lifecycle)
docker compose exec commerce-api python -m alembic upgrade head

# 4. Seed the official dataset (idempotent: 120 restaurants, 3,000 dishes)
docker compose exec commerce-api python -m app.scripts.seed_dataset

# 5. Verify service health and readiness
curl http://localhost:8000/health
curl http://localhost:8000/api/health/database
curl http://localhost:8001/health
curl http://localhost:8001/ready
```

## Implemented Commerce API Endpoints (`http://localhost:8000`)

See [commerce-api/README.md](commerce-api/README.md) for request/response schemas, fee policy, error codes, and examples.

- **Health:** `GET /health`, `GET /api/health/database`
- **Authentication & Tokens:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` (real JWT `jti` revocation), `GET /api/auth/me`, `POST /api/auth/mcp-tokens`, `GET /api/auth/mcp-tokens`, `DELETE /api/auth/mcp-tokens/{token_id}`
- **Internal Resolver (hidden from OpenAPI):** `POST /internal/auth/resolve-mcp-token` (requires `X-Internal-Service-Secret`)
- **Automated Evaluation Token:** `POST /api/eval/token` (exact `{"token": "..."}` response; creates a fresh isolated user per call supporting `veg`, `jain`, `eggetarian`, `nonveg`)
- **Profile:** `GET /api/profile`, `PATCH /api/profile`
- **Catalog & ETA Search:** `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu`
- **Cart (single active restaurant per user):** `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
- **Checkout & Dual Approvals:** `POST /api/checkout/preview`, `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override`, `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value`, `POST /api/checkout/place-order`
- **Orders & Tracking:** `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel` (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` simulator; cancellable before `OUT_FOR_DELIVERY`)

## Remote MCP Server (`http://localhost:8001/mcp`)

Transport: **Streamable HTTP** (`stateless_http=True`, official MCP Python SDK `1.30.0`). Every request requires `Authorization: Bearer <YOUR_MCP_TOKEN>` and re-validates the token against `POST /internal/auth/resolve-mcp-token`.

| # | Tool | Purpose |
| --- | --- | --- |
| 1 | `search_restaurants` | Search restaurants by city, cuisine, diet, price, rating, ETA, and open status (closed excluded by default) |
| 2 | `get_menu` | Retrieve restaurant menu with dietary, Jain-friendly, spice (`0–5`), allergen, prep time, and availability metadata (`null` stays unknown) |
| 3 | `add_to_cart` | Add dishes with backend-enforced dietary, allergen, unknown-metadata, availability, and single-restaurant cart checks |
| 4 | `view_cart` | View active cart with server-computed subtotal, delivery fee, service fee, payable total, ETA, and approval flags |
| 5 | `preview_order` | Revalidate cart and return a backend-generated, single-use expiring `confirmation_id` plus required approval steps |
| 6 | `place_order` | Atomically place order using `confirmation_id` after explicit confirmation and any required server-side approvals |
| 7 | `track_order` | Track user-owned order status, item snapshots, ETA, and status history |
| 8 | `cancel_order` | Cancel eligible user-owned orders (before `OUT_FOR_DELIVERY`) |

### Obtain a Bearer Token

```powershell
# Fresh evaluation user (no signup required)
curl -X POST http://localhost:8000/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Registered users can also log in via `POST /api/auth/login` and mint revocable tokens via `POST /api/auth/mcp-tokens` (raw token returned once; SHA-256 hash persisted).

### Connect External MCP Clients

- **Cursor (`.cursor/mcp.json`):**
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "url": "http://localhost:8001/mcp",
        "headers": { "Authorization": "Bearer YOUR_MCP_TOKEN" }
      }
    }
  }
  ```
- **MCP Inspector** (requires Node `>=22.23.4` for `@modelcontextprotocol/inspector@2.x`): run `npx @modelcontextprotocol/inspector`, select **Streamable HTTP**, URL `http://localhost:8001/mcp`, and header `Authorization: Bearer <YOUR_MCP_TOKEN>`.
- **Claude Desktop (via `mcp-remote` bridge):** see [mcp-server/README.md](mcp-server/README.md).

> For remote deployments (e.g., Render), set `MCP_ALLOWED_HOSTS=<your-mcp-hostname>` so DNS rebinding protection accepts the public `Host` header.

## Key Security & Architecture Decisions

- **Password Hashing:** **Argon2id** via `argon2-cffi`.
- **Token Security:** Short-lived JWTs with database-backed `jti` revocation on logout; opaque `tg_mcp_*` bearer tokens and `tg_conf_*` confirmation IDs stored **only as SHA-256 hashes**.
- **Zero-Trust Backend Guardrails:** Dietary (`veg`, `jain`, `eggetarian`, `nonveg`), allergen, unknown-metadata (`SQL NULL` and non-array JSONB conservatively rejected), closed-restaurant, unavailable-dish, and server-authoritative pricing checks run exclusively in `commerce-api`.
- **Independent Dual Approvals:** Saved `default_budget` overrides and high-value orders (`> ₹2,000`) require **separate** explicit server-recorded approvals bound to the exact `confirmation_id` and `quoted_total`. LLM-supplied approval booleans are ignored.
- **Prompt-Injection Defense:** Restaurant descriptions are isolated as untrusted data (`untrusted_description` in MCP outputs) and never interpreted as instructions.
- **LLM Provider Design (Upcoming `genie-agent`):** Provider-independent adapter defaulting to OpenAI-compatible HTTP (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`), extensible to native Gemini and Anthropic adapters.

## Automated Tests

Tests run inside the Linux Docker containers against the isolated `twiggy_genie_test` database and never mutate `twiggy_genie`:

- **Commerce API (`32 passed`):** auth, JWT revocation, profiles, MCP/eval tokens, guardrails, ETA search, cart, checkout security, dual approvals, concurrent replay protection, order cancellation, simulator lifecycle, migrations, importer idempotency, and catalog APIs.
- **MCP Server (`7 passed`):** exact 8 tools & zero forbidden args, canonical error mapping, secret redaction, `/health` & `/ready`, `401` auth rejections (missing/invalid/expired/revoked), and live Streamable HTTP E2E flows across all 8 tools using the official MCP Python SDK client.

```powershell
# Run Commerce API tests against isolated twiggy_genie_test
docker compose run --rm --no-deps `
  -v "${PWD}\commerce-api\tests:/app/tests:ro" `
  -v "${PWD}\commerce-api\pytest.ini:/app/pytest.ini:ro" `
  commerce-api python -c "import os, subprocess, sys; from sqlalchemy.engine import make_url; u = make_url(os.environ['DATABASE_URL']).set(database='twiggy_genie_test').render_as_string(hide_password=False); env = dict(os.environ, DATABASE_URL=u, TEST_DATABASE_URL=u, ORDER_SIM_ENABLED='false'); sys.exit(subprocess.call([sys.executable, '-m', 'pytest', '-o', 'cache_dir=/tmp/.pytest_cache', '-v'], env=env))"

# Run MCP server unit tests
docker compose run --rm --no-deps `
  -v "${PWD}\mcp-server\tests:/app/tests:ro" `
  -v "${PWD}\mcp-server\pytest.ini:/app/pytest.ini:ro" `
  mcp-server python -m pytest -o cache_dir=/tmp/.pytest_cache tests/test_mcp_unit.py -v
```

*(For full Streamable HTTP E2E MCP tests against isolated test containers, see `mcp-server/tests/test_mcp_e2e.py` and [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md).)*

## Host Environment Notes

| Tool | Detected on Host | Notes |
| --- | --- | --- |
| Docker | `29.9.3` | Primary local runtime for PostgreSQL `18.6`, `commerce-api`, and `mcp-server` (`python:3.12-slim` containers) |
| Node.js / npm | `v20.20.0` / `11.11.1` | Sufficient for `web/`; MCP Inspector v2 (`@latest`) requires Node `>=22.23.4` |
| Python | `3.14.7` | Host `.venv` hits Windows Application Control on some native wheels; Docker avoids this cleanly |
| Git | `2.55.0.windows.5` | Connected to public repo `origin` |

## Dataset Placement

Raw dataset files are **excluded from version control** (`.gitignore` ignores `data/raw/`). Before running `seed_dataset`, extract `twiggy_genie_v1.zip` locally to:

```text
data/raw/twiggy_genie_v1/
├── README.md
├── restaurants.json
├── restaurants.csv
├── dishes.json
├── dishes.csv
└── intents.json
```

Then run `docker compose exec commerce-api python -m app.scripts.seed_dataset` (idempotent; auto-prefers JSON and skips equivalent CSV).
