# Twiggy Genie

AI-powered food ordering platform built with **three independently runnable backend services** (`commerce-api`, `mcp-server`, `genie-agent`), a standalone **React + Vite** web application (`web`), and **PostgreSQL 18.6** (Docker locally, Neon-compatible in production).

> **Current Status:** All platform components (`postgres`, `commerce-api`, `mcp-server`, `genie-agent`, `web`, and `evaluations`) are implemented with Groq Cloud live LLM integration, natural-language voice ordering (STT/TTS), English/Hindi/Hinglish conversations, collaborative group ordering via hashed invite links, and Open-Meteo weather + time-of-day recommendations.

## Services Overview

| Service | Port | Tech Stack | Status | Responsibility |
| --- | --- | --- | --- | --- |
| `postgres` | `5432` | PostgreSQL `18.6` (Docker) / Neon (Prod) | Running & healthy | Authoritative relational DB (`public`: 12 Commerce tables; `genie`: 4 Agent tables) |
| `commerce-api` | `8000` | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Argon2id | Running & healthy | Auth, profiles, MCP/eval tokens, catalog, ETA search, guardrails, cart, checkout, approvals, orders, status simulator |
| `mcp-server` | `8001` | Official MCP Python SDK (`1.30.0`), Starlette, Streamable HTTP | Running & healthy | Remote `/mcp` endpoint (exact 8 typed tools) + authenticated non-tool `/mcp/approvals/*` & `/mcp/cart-actions/*` routes |
| `genie-agent` | `8002` | FastAPI, OpenAI-compatible LLM adapter, MCP Python client, Fernet | Running & healthy | SSE streaming AI ordering agent, conversation persistence (`genie` schema), short-lived MCP token bridge, deterministic confirmation gate |
| `web` | `5173` | React 18, Vite 6, TypeScript, Tailwind CSS, TanStack Query, Zustand, Nginx | Running & healthy | Standalone web app for Genie streaming chat, live cart, restaurant/menu discovery, dual approvals, tracking, and profile/settings |

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Service boundaries, security model, dual approval workflow, order lifecycle, and repository layout
- [commerce-api/README.md](commerce-api/README.md) — Commerce API endpoints, migrations, fee policy, error codes, and curl examples
- [mcp-server/README.md](mcp-server/README.md) — Remote Streamable HTTP MCP server (`/mcp`), 8 tools, and client configurations
- [genie-agent/README.md](genie-agent/README.md) — Genie AI agent API, SSE events, Fernet encryption, ephemeral token bridge, and LLM configuration
- [web/README.md](web/README.md) — React frontend setup, `sessionStorage` JWT strategy, Fetch SSE streaming, build, and test commands
- [evaluations/README.md](evaluations/README.md) — Isolated `docker-compose.eval.yml` evaluation framework, 40-intent runner, adversarial Tests A–F, performance suite, and honest report outputs
- [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) — MCP authentication flow, approval security, canonical error codes, and quickstart
- [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md) — Verified analysis of `twiggy_genie_v1` (120 restaurants, 3,000 dishes, 40 intents, 8 prompt injections, 9 closed restaurants)
- [docs/ADVANCED_CONVERSATIONAL_FEATURES.md](docs/ADVANCED_CONVERSATIONAL_FEATURES.md) — Unrestricted NLU, Hinglish/Hindi support, voice STT/TTS, group ordering & invite security, Open-Meteo weather + time recommendations, and known limitations
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — PostgreSQL schema (`public` including `group_orders`, `group_order_members`, `group_order_items`, `group_order_invites`, and `user_profiles.preferred_language`, plus `genie` schema)
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — Detailed delivery and verification plan
- [.env.example](.env.example) — Environment variable template for local Compose and production deployments

## Quick Start (Docker Compose)

Ensure **Docker Desktop** is running, and place the extracted official dataset under `data/raw/twiggy_genie_v1/` (see [Dataset Placement](#dataset-placement)).

```powershell
# 1. Create local environment file (never commit .env)
Copy-Item .env.example .env
# Populate POSTGRES_PASSWORD, JWT_SECRET_KEY, INTERNAL_SERVICE_SECRET, and GENIE_ENCRYPTION_KEY (Fernet key) in .env

# 2. Build and start PostgreSQL 18.6, Commerce API, MCP Server, Genie Agent, and Web App
docker compose up -d --build postgres commerce-api mcp-server genie-agent web

# 3. Run Alembic database migrations (separate version tables for public and genie schemas)
docker compose exec commerce-api python -m alembic upgrade head
docker compose exec genie-agent python -m alembic upgrade head

# 4. Seed the official dataset (idempotent: 120 restaurants, 3,000 dishes)
docker compose exec commerce-api python -m app.scripts.seed_dataset

# 5. Verify service health and readiness
curl http://localhost:8000/health
curl http://localhost:8000/api/health/database
curl http://localhost:8001/health
curl http://localhost:8001/ready
curl http://localhost:8002/health
curl http://localhost:8002/health/ready
curl http://localhost:5173/healthz
```

## Implemented Commerce API Endpoints (`http://localhost:8000`)

See [commerce-api/README.md](commerce-api/README.md) for request/response schemas, fee policy, error codes, and examples.

- **Health:** `GET /health`, `GET /api/health/database`
- **Authentication & Tokens:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` (real JWT `jti` revocation), `GET /api/auth/me`, `POST /api/auth/mcp-tokens`, `GET /api/auth/mcp-tokens`, `DELETE /api/auth/mcp-tokens/{token_id}`
- **Internal Resolver (hidden from OpenAPI):** `POST /internal/auth/resolve-mcp-token` (requires `X-Internal-Service-Secret`)
- **Automated Evaluation Token:** `POST /api/eval/token` (exact `{"token": "..."}` response; creates a fresh isolated user per call supporting `veg`, `jain`, `eggetarian`, `nonveg`)
- **Profile:** `GET /api/profile`, `PATCH /api/profile` (includes `preferred_language`: `auto|en|hi|hinglish`)
- **Group Orders (hashed invites & scoped member tokens):** `POST /api/groups`, `GET /api/groups`, `GET /api/groups/{ref}`, `POST /api/groups/{ref}/invite-preview`, `POST /api/groups/{ref}/invite`, `DELETE /api/groups/{ref}/invite/{invite_id}`, `POST /api/groups/{ref}/join`, `DELETE /api/groups/{ref}/members/{member_id}`, `POST/PATCH/DELETE /api/groups/{ref}/items*`, `POST /api/groups/{ref}/lock`, `POST /api/groups/{ref}/cancel`, `POST /api/groups/{ref}/checkout/{preview,approve-budget-override,approve-high-value,confirm}`, `GET /api/groups/{ref}/events` (SSE)
- **Contextual Suggestions (Open-Meteo + local meal period):** `GET /api/suggestions` (proxied by Genie at `GET /api/genie/suggestions`)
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

## Genie Agent API (`http://localhost:8002`)

See [genie-agent/README.md](genie-agent/README.md) for architecture details, SSE events, and live LLM configuration.

- **Health:** `GET /health`, `GET /health/ready`
- **Streaming Chat (Bearer JWT):** `POST /api/genie/chat/stream` (Server-Sent Events emitting `conversation.created`, `message.started`, `message.delta`, `agent.status`, `tool.started`, `tool.completed`, `tool.failed`, `clarification.required`, `order.preview`, `approval.required`, `order.confirmation.required`, `order.placed`, `order.cancelled`, `error`, `message.completed`)
- **Conversations (Bearer JWT, user-scoped):** `GET /api/genie/conversations`, `GET /api/genie/conversations/{conversation_id}`, `PATCH /api/genie/conversations/{conversation_id}`, `DELETE /api/genie/conversations/{conversation_id}`
- **Security Bridge:** Short-lived per-request MCP bearer tokens (`expires_in_minutes=10`) are kept strictly in RAM and revoked immediately on exit; pending `confirmation_id` values are encrypted at rest with **Fernet** in `genie.pending_order_actions` and never sent to the LLM, SSE stream, or logs.
- **Deterministic Confirmation Gate:** Direct LLM `place_order` calls are blocked; budget overrides and `> ₹2,000` approvals execute only via authenticated non-tool MCP endpoints (`/mcp/approvals/budget-override`, `/mcp/approvals/high-value`) and final `place_order` executes only after explicit confirmation.

## Key Security & Architecture Decisions

- **Password Hashing:** **Argon2id** via `argon2-cffi`.
- **Token Security:** Short-lived JWTs with database-backed `jti` revocation on logout; opaque `tg_mcp_*` bearer tokens and `tg_conf_*` confirmation IDs stored **only as SHA-256 hashes** in `public` tables (and Fernet-encrypted at rest in `genie.pending_order_actions`).
- **Log Redaction:** Structured JSON logging + `uvicorn.access` filter across all three services scrub `tg_mcp_*`, `tg_conf_*`, and `sk-*` literals and redact sensitive keys (`Authorization`, cookies, passwords, confirmation IDs, API keys).
- **Zero-Trust Backend Guardrails:** Dietary (`veg`, `jain`, `eggetarian`, `nonveg`), allergen, unknown-metadata (`SQL NULL` and non-array JSONB conservatively rejected), closed-restaurant, unavailable-dish, and server-authoritative pricing checks run exclusively in `commerce-api`.
- **Independent Dual Approvals:** Saved `default_budget` overrides and high-value orders (`> ₹2,000`) require **separate** explicit server-recorded approvals bound to the exact `confirmation_id` and `quoted_total`. LLM-supplied approval booleans are ignored.
- **Prompt-Injection Defense:** Restaurant descriptions are isolated as untrusted data (`untrusted_description` in MCP outputs and `<untrusted_tool_data>` framing in Genie LLM context) and never interpreted as instructions.
- **LLM Provider Design (`genie-agent`):** Provider-independent adapter defaulting to OpenAI-compatible HTTP (`GENIE_LLM_BASE_URL` / `LLM_BASE_URL`, `GENIE_LLM_API_KEY` / `LLM_API_KEY`, `GENIE_LLM_MODEL` / `LLM_MODEL`), extensible to native Gemini and Anthropic adapters.

## Automated Tests

Tests run inside the Linux Docker containers against the isolated `twiggy_genie_test` database and never mutate `twiggy_genie`:

- **Commerce API (`32 passed`):** auth, JWT revocation, profiles, MCP/eval tokens (including `expires_in_minutes`), guardrails, ETA search, cart, checkout security, dual approvals, concurrent replay protection, order cancellation, simulator lifecycle, migrations, importer idempotency, and catalog APIs.
- **MCP Server (`8 passed`):** exact 8 tools & zero forbidden args, canonical error mapping, secret redaction, `/health` & `/ready`, `401` auth rejections (missing/invalid/expired/revoked), live Streamable HTTP E2E flows across all 8 tools, and authenticated non-tool `/mcp/approvals/*` & `/mcp/cart-actions/*` routes.
- **Genie Agent (`10 passed, 1 skipped`):** Fernet encryption/fail-closed checks, intent parser (including ETA vs budget disambiguation), clarifying planner, deterministic confirmation gate, prompt-injection framing & log scrubbing, read-only retry vs zero `place_order` retry, OpenAI-compatible SSE streaming/errors (`httpx.MockTransport`), rate/concurrency limiter, verified-cost calculation, and full live E2E over real Streamable HTTP MCP (auth/IDOR, ephemeral token revocation, multi-turn cart edits, dual independent approvals, blocked direct LLM `place_order`, expired & out-of-band invalidated previews, and provider error recovery). `tests/test_llm_live.py` skips cleanly when no live LLM API key is configured.
- **Web Frontend (`11 passed` Vitest + `1/1 passed` Playwright Chromium E2E):** Fetch SSE stream parser (all 15 events, partial chunks, CRLF, malformed JSON), protected routes & `sessionStorage`-only auth handling, `OrderPreviewCard` dual independent approval gating & stale-cart protection, collapsible `ToolExecutionTrace`, static security checks, and live Chromium E2E against isolated `http://localhost:5174` (zero direct browser MCP/`place-order` calls).
- **Evaluation & Adversarial Framework (`4/4` unit tests, `19/19` adversarial security checks, `6 PASS / 0 FAIL / 34 BLOCKED` official intents):** Isolated `docker-compose.eval.yml` stack (`twiggy_genie_eval`). Free-form LLM evaluation of the 34 LLM-dependent intents stays honestly **`BLOCKED`** (`LIVE_LLM_KEY_NOT_CONFIGURED`) until a real `GENIE_LLM_API_KEY` is configured. See [evaluations/results/report.md](evaluations/results/report.md).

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
| Docker | `29.9.3` | Primary local runtime for PostgreSQL `18.6`, `commerce-api`, `mcp-server`, and `genie-agent` (`python:3.12-slim` containers) |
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
