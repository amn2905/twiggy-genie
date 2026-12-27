# Twiggy Genie

**AI-powered conversational food ordering built on the Model Context Protocol (MCP), with deterministic server-side safety and financial guardrails.**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL 18.6](https://img.shields.io/badge/PostgreSQL-18.6-4169E1?logo=postgresql&logoColor=white)
![Redis 7](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP%20(%2Fmcp)-111827)

Twiggy Genie separates conversational AI from commerce authority. Customers order through the built-in Genie assistant or compatible external MCP clients (Cursor, MCP Inspector, or custom SDK integrations), while **every dietary restriction, allergen exclusion, unknown-metadata rejection, budget override, high-value approval (`> ₹2,000`), and single-use order confirmation** is enforced deterministically by the backend Commerce API and PostgreSQL.

> **Release status:** **CONDITIONALLY READY** for owner deployment. Core engineering, automated tests, container hardening, and production startup validators pass locally; external gates (live LLM quota rerun, physical voice device checks, Cursor Desktop verification, authorized staging penetration test, and production infrastructure/migration execution) remain separate owner-managed items. See [Known Limitations](#known-limitations) and [Release-Readiness Status](#release-readiness-status).

---

## Table of Contents

1. [Product Overview](#product-overview)
2. [Key Product Capabilities](#key-product-capabilities)
3. [How Twiggy Genie Works](#how-twiggy-genie-works)
4. [Core User Journeys](#core-user-journeys)
5. [Architecture Overview](#architecture-overview)
6. [Technology Stack](#technology-stack)
7. [Repository Structure](#repository-structure)
8. [System Requirements](#system-requirements)
9. [Local Development Setup](#local-development-setup)
10. [Environment Configuration](#environment-configuration)
11. [Database Setup and Migrations](#database-setup-and-migrations)
12. [Running All Application Services](#running-all-application-services)
13. [Frontend Setup](#frontend-setup)
14. [Commerce API](#commerce-api)
15. [MCP Server](#mcp-server)
16. [Genie Agent](#genie-agent)
17. [Available MCP Tools](#available-mcp-tools)
18. [API Reference](#api-reference)
19. [Testing Instructions](#testing-instructions)
20. [Docker Build and Local Container Execution](#docker-build-and-local-container-execution)
21. [Security and Privacy Architecture](#security-and-privacy-architecture)
22. [Configuration Reference](#configuration-reference)
23. [Troubleshooting](#troubleshooting)
24. [Known Limitations](#known-limitations)
25. [Release-Readiness Status](#release-readiness-status)
26. [Deployment Prerequisites](#deployment-prerequisites)
27. [License](#license)

---

## Product Overview

Most AI shopping assistants rely on prompt instructions alone to respect allergies, budgets, and checkout consent. Twiggy Genie treats the LLM as an untrusted planner:

- **One shared ordering path:** Genie uses the exact same remote Streamable HTTP MCP server (`/mcp`) available to external AI clients. There is no separate simulated shortcut for the web assistant.
- **Zero-trust backend enforcement:** Allergen, dietary (`veg`, `jain`, `eggetarian`, `nonveg`), unknown-metadata (`NULL`), closed-restaurant, delivery-fee-inclusive budget, and `> ₹2,000` approval rules execute exclusively inside the Commerce API.
- **Explicit, auditable checkout:** Order placement requires an unexpired, single-use confirmation ID bound to the exact cart state, approved outside the LLM's direct control.

---

## Key Product Capabilities

| Capability | Status | Details |
| --- | :---: | --- |
| **Conversational food discovery** | Implemented | Natural-language requests for cuisine, spice, budget, ETA, quantities, and substitutions via OpenAI-compatible tool calling (`context_json` tracks multi-turn references). |
| **English, Hindi & Hinglish interaction** | Implemented | Persisted `preferred_language` (`auto`, `en`, `hi`, `hinglish`) with script and discourse-marker detection. Live response adherence depends on the configured LLM provider. |
| **Restaurant & menu discovery** | Implemented | Search, rating/open/price/cuisine/ETA filters, and menu browsing across the imported catalog (120 restaurants, 3,000 dishes) preserving `null`/unknown dietary and allergen fields. |
| **Personalized recommendations** | Conditional | City-local meal-window and Open-Meteo weather soft ranking (`GET /api/suggestions`). Requires `WEATHER_ENABLED=false` in commercial production unless an Open-Meteo commercial license or self-hosted endpoint is configured. |
| **Dietary & allergen-aware ordering** | Implemented | Backend guardrails enforce `veg`, `nonveg`, `jain`, `eggetarian`, and normalized allergen exclusions; missing or non-array allergen metadata is conservatively rejected. |
| **Intelligent cart management** | Implemented | Single-restaurant cart enforcement, quantity updates (`1–50`), removal, clearing, server-computed fees/totals, and Haversine ETA estimation. |
| **Order preview & explicit confirmation** | Implemented | Single-use SHA-256-hashed `confirmation_id` (Fernet-encrypted inside Genie), independent default-budget override and `> ₹2,000` approvals, atomic replay/double-place protection. |
| **Live order tracking** | Implemented | Authenticated Fetch-SSE (`GET /api/orders/{order_id}/events`) backed by durable PostgreSQL `order_events`, `Last-Event-ID` replay, Redis Pub/Sub cross-instance wakeup, distributed per-user SSE caps, and REST fallback. |
| **Collaborative group ordering** | Implemented | Shared rooms with hashed expiring invites (`#invite=...` URL fragment), authenticated and guest (`X-Group-Member-Token`) member additions checked against each member's diet/allergens, live SSE updates, locking, and consolidated approvals/checkout. *Payment splitting is not implemented.* |
| **Persistent preference memory** | Implemented | Learns cuisines, dishes, restaurants, spend range, spice level, and time windows from completed (`DELIVERED`) orders (`>= 2` orders; cancelled excluded), isolated in `<untrusted_preference_data>`. Users can inspect, edit, delete, or pause learning in Settings. |
| **Two-way voice interaction** | Conditional | Browser `Web Speech API` STT with index-keyed segments and `SpeechSynthesis` TTS queue (`en-IN`/`hi-IN`), plus optional disabled-by-default server STT proxy (`GENIE_STT_API_KEY`). Browser compatibility varies; physical device microphone/speaker acceptance remains pending. |
| **Payment processing** | Unavailable | No payment gateway integration is included; checkout operates on server-computed INR totals and approval gates. |

---

## How Twiggy Genie Works

1. **Authenticate:** Users register and sign in via `commerce-api`, receiving an `HttpOnly; SameSite` JWT session cookie paired with an `X-CSRF-Token` double-submit header (JWT is never written to `localStorage` or `sessionStorage`).
2. **Discover & Filter:** Genie requests a short-lived ephemeral MCP Bearer token (`10 min`, RAM-only), connects to `mcp-server` (`/mcp`) via the official MCP Python SDK client, and invokes `search_restaurants` / `get_menu`.
3. **Validate & Cart:** `add_to_cart` delegates to `commerce-api`, which enforces dietary rules, allergen exclusions, unknown-metadata rejection, restaurant open status, dish availability, and single-restaurant cart constraints.
4. **Preview & Approve:** `preview_order` mints a single-use `confirmation_id` and returns authoritative totals (including delivery fee) plus independent approval flags (`default_budget` override and `> ₹2,000` high-value threshold). Approvals are recorded exclusively via non-tool authenticated endpoints—never via LLM-generated booleans.
5. **Confirm & Track:** After explicit user confirmation, `place_order` consumes the confirmation atomically and appends immutable order snapshots and `order_events`. The UI subscribes over authenticated Fetch-SSE and updates both `/orders/:orderId` and active chat order cards in place.

---

## Core User Journeys

- **Solo conversational order:** Sign up → set city, budget, diet, and allergens → ask Genie (EN/Hindi/Hinglish or voice) → review dietary-checked cards → preview total → complete required approvals → explicitly confirm → track live SSE updates.
- **Direct catalog browsing:** Filter restaurants (`/restaurants`) by cuisine, rating, open status, price, and ETA → browse menu (`/restaurants/:restaurantId`) → add items to Live Cart → checkout with confirmation protection.
- **Collaborative group order:** Host creates room (`/groups/create`) → shares `#invite=...` link → teammates/guests add items validated against their own safety rules → host locks room, approves consolidated total if needed, and places one order.
- **External MCP client order:** Obtain a revocable `tg_mcp_*` Bearer token (`Settings` or `POST /api/auth/mcp-tokens`) → connect Cursor, MCP Inspector, or custom Streamable HTTP client to `/mcp` → execute the eight standard tools under the same backend guardrails.

---

## Architecture Overview

```mermaid
flowchart LR
    Browser["Web App (React + Vite + Nginx, :5173)"]
    ExtClient["External MCP Client (Cursor / Inspector / SDK)"]
    Agent["Genie Agent (FastAPI, :8002)"]
    MCP["MCP Server (FastMCP /mcp, :8001)"]
    API["Commerce API (FastAPI, :8000)"]
    DB[("PostgreSQL 18.6 (:5432)")]
    Redis[("Redis 7 (:6379)")]
    LLM["OpenAI-Compatible LLM API"]
    Weather["Open-Meteo API (Optional)"]

    Browser -->|"Same-origin /api/ & /api/genie/ (Cookie + CSRF / SSE)"| API
    Browser -->|"SSE Chat & Suggestions"| Agent
    Agent -->|"Tool-calling & streaming"| LLM
    Agent -->|"Official MCP SDK Client (/mcp) + Non-tool actions"| MCP
    ExtClient -->|"Streamable HTTP (/mcp) + Bearer tg_mcp_*"| MCP
    MCP -->|"Token resolve (X-Internal-Service-Secret) & REST"| API
    API -->|"SQLAlchemy 2.0 (public schema)"| DB
    Agent -->|"SQLAlchemy 2.0 (genie schema)"| DB
    API -->|"Rate limits, Pub/Sub & SSE ZSET leases"| Redis
    MCP -->|"Rate limits"| Redis
    Agent -->|"Rate limits"| Redis
    API -.->|"Optional weather fetch"| Weather
```

### Architectural Invariants

- **Commerce API owns business logic:** Pricing, guardrails, approvals, confirmations, and order state live solely in `commerce-api`.
- **Stateless MCP Server:** `mcp-server` contains zero database drivers or direct PostgreSQL queries; it resolves tokens via `POST /internal/auth/resolve-mcp-token`.
- **Frontend isolation:** `web/` never connects directly to PostgreSQL or `/mcp` and never holds LLM keys, internal secrets, or raw MCP tokens.
- **Independent Alembic histories:** `public.alembic_version` (Commerce API) and `genie.alembic_version_genie` (Genie Agent) migrate independently.

See [ARCHITECTURE.md](ARCHITECTURE.md) for sequence diagrams and service boundaries.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend (`web/`)** | React `18.3`, Vite `6.2`, TypeScript `5.7`, Tailwind CSS `3.4`, Radix UI components, Lucide React, React Router `7`, TanStack Query `5`, Zustand `5`, Framer Motion, React Hook Form, Zod `4`, Sonner, `react-markdown` + `remark-gfm`, Nginx unprivileged `1.28.3-r12` (Alpine `3.23.8`) |
| **Backend Services** | Python `3.12` (digest-pinned `python:3.12-alpine`), FastAPI, Starlette, Uvicorn, Pydantic v2, `pydantic-settings`, `httpx` |
| **AI & MCP** | OpenAI-compatible LLM adapter (supports Gemini, Groq, OpenAI, OpenRouter), official MCP Python SDK (`FastMCP`, Streamable HTTP, `stateless_http=True`), protocol `2025-11-25` |
| **Data & Coordination** | PostgreSQL `18.6` (Neon-compatible `?sslmode=require`), SQLAlchemy `2.0`, Alembic, `psycopg` v3, Redis `7` (rate limiting, Pub/Sub, distributed TTL-leased SSE caps) |
| **Security** | Argon2id (`argon2-cffi`), PyJWT (`HS256`/`HS384`/`HS512`) with DB-backed `jti` revocation, `HttpOnly; SameSite` cookies + `X-CSRF-Token` double-submit, SHA-256-hashed opaque tokens, Fernet at-rest encryption, DNS rebinding protection, non-root `CapDrop: [ALL]`, `no-new-privileges` |
| **Testing & QA** | `pytest`, `pytest-asyncio`, Vitest `4`, React Testing Library, Playwright (Chromium), custom evaluation/adversarial suite (`evaluations/`), Trivy `v0.77.0`, `pip-audit`, `npm audit` |

---

## Repository Structure

```text
twiggy-genie/
├── commerce-api/          # Authoritative FastAPI Commerce API, models, migrations & tests
├── mcp-server/            # Stateless FastMCP Streamable HTTP server (/mcp) & non-tool actions
├── genie-agent/           # FastAPI AI agent, official MCP client, SSE, NLU/voice & genie migrations
├── web/                   # React + Vite + TypeScript SPA, unprivileged Nginx config & E2E tests
├── evaluations/           # 40-intent evaluation runner, adversarial safety & classifier tests
├── docs/                  # Architecture, DB design, MCP, tracking, preference & runbook docs
├── qa/results/            # Versioned QA, Trivy, Playwright, evaluation & readiness reports
├── data/                  # Local dataset mount (data/raw/twiggy_genie_v1/ is gitignored)
├── docker-compose.yml     # Local development stack (6 containers, loopback-bound ports)
├── docker-compose.eval.yml# Isolated evaluation stack
├── docker-compose.qa.yml  # Isolated QA stack (ports 5434/6380/8200/8201/8202/5175)
├── ARCHITECTURE.md        # System architecture and integration risks
└── .env.example           # Placeholder environment template (never commit .env)
```

---

## System Requirements

| Requirement | Notes |
| --- | --- |
| **Docker & Docker Compose** | Primary runtime for reproducible local, QA, and evaluation environments (container builds use `python:3.12-alpine`, `node:20-alpine`, `nginxinc/nginx-unprivileged:1.28-alpine`, `postgres:18.6`, `redis:7-alpine`). |
| **Node.js & npm** | Optional for running `web/` outside Docker (`Node 20+`). `Node >=22.23.4` is needed only for `@modelcontextprotocol/inspector@2.x`. |
| **Dataset package** | `twiggy_genie_v1` extracted locally under `data/raw/twiggy_genie_v1/` (excluded from Git via `.gitignore`). |
| **LLM API key** | Required only for live Genie chat turns (not required for deterministic catalog, cart, checkout, tracking, or automated unit/E2E runs). |

---

## Local Development Setup

```powershell
git clone https://github.com/amn2905/twiggy-genie.git
cd twiggy-genie
Copy-Item .env.example .env
```

Set strong unique values in `.env` for `POSTGRES_PASSWORD`, `JWT_SECRET_KEY` (>= 32 chars), `INTERNAL_SERVICE_SECRET` (>= 32 chars), and `GENIE_ENCRYPTION_KEY`:

```powershell
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Extract `twiggy_genie_v1.zip` into:

```text
data/raw/twiggy_genie_v1/
├── README.md
├── restaurants.json
├── restaurants.csv
├── dishes.json
├── dishes.csv
└── intents.json
```

See [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md) for dataset fields and known data quirks.

---

## Environment Configuration

All runtime settings load from environment variables; templates live in [.env.example](.env.example).

- Set `GENIE_LLM_PROVIDER=openai_compatible`, `GENIE_LLM_BASE_URL`, `GENIE_LLM_MODEL`, and `GENIE_LLM_API_KEY` (blank `GENIE_LLM_*` values fall back to `LLM_*`).
- Production deployments **must** set `APP_ENV=production`, `LOG_LEVEL=INFO` (never `DEBUG`), `ORDER_SIM_ENABLED=false`, `WEATHER_ENABLED=false` (unless commercially licensed), `COOKIE_SECURE=true`, `https://` `CORS_ORIGINS`, non-loopback `DATABASE_URL` with a strong password, and `rediss://` `REDIS_URL`. All three backend services execute fail-closed `validate_production_safety()` checks on startup.

See the full [Configuration Reference](#configuration-reference) below.

---

## Database Setup and Migrations

Both schemas live in PostgreSQL `18.6` (compatible with Neon PostgreSQL via `?sslmode=require`) with separate Alembic revision tables:

- `public.alembic_version` (Commerce API): target head **`0005_order_events`** (`0001 → 0002 → 0003 → 0004_preference_memory → 0005_order_events`).
- `genie.alembic_version_genie` (Genie Agent): target head **`g001_genie_initial`**.

```powershell
# Apply migrations to both schemas
docker compose exec commerce-api python -m alembic upgrade head
docker compose exec genie-agent python -m alembic upgrade head

# Seed the official catalog (idempotent: 120 restaurants, 3,000 dishes)
docker compose exec commerce-api python -m app.scripts.seed_dataset
```

> **Note:** On the audited workstation, the local development database `twiggy_genie` was intentionally left at `0003_group_orders_and_language` while `0004`/`0005` were verified on isolated QA and disposable drill databases. See [docs/G4_2_DATABASE_RELEASE_RUNBOOK.md](docs/G4_2_DATABASE_RELEASE_RUNBOOK.md) before upgrading existing databases (downgrading past `0004`/`0005` permanently drops `user_preferences`, `preference_learning_enabled`, and `order_events`).

---

## Running All Application Services

```powershell
docker compose up -d --build postgres redis commerce-api mcp-server genie-agent web
```

All published ports bind strictly to `127.0.0.1` by default:

| Service | Local URL | Health / Readiness Endpoints |
| --- | --- | --- |
| **Web App (Nginx)** | `http://127.0.0.1:5173` | `GET /healthz` (`200 OK`, `text/plain`) |
| **Commerce API** | `http://127.0.0.1:8000` | `GET /health`, `GET /api/health/database` |
| **MCP Server** | `http://127.0.0.1:8001` (`/mcp`) | `GET /health`, `GET /ready` |
| **Genie Agent** | `http://127.0.0.1:8002` | `GET /health`, `GET /health/ready` |
| **PostgreSQL `18.6`** | `127.0.0.1:5432` | `pg_isready` |
| **Redis `7`** | `127.0.0.1:6379` | `redis-cli ping` |

---

## Frontend Setup

Run the SPA outside Docker during active UI development:

```powershell
cd web
npm ci
npm run dev
```

Frontend routes (`web/src/app/router.tsx`):
- **Public:** `/`, `/login`, `/register`, `/group/:publicId/join`, `/group/:publicId`
- **Authenticated:** `/onboarding`, `/genie`, `/restaurants`, `/restaurants/:restaurantId`, `/groups`, `/groups/create`, `/orders`, `/orders/:orderId`, `/profile`, `/settings`

Production builds output zero source maps (`dist/assets/`). Nginx (`web/nginx.conf`) serves static assets with `Cache-Control: public, max-age=31536000, immutable` plus security headers, and reverse-proxies `/api/` and `/api/genie/` with `proxy_buffering off` for SSE streaming.

---

## Commerce API

`commerce-api/` is the authoritative business-logic service (`public` schema, Argon2id, JWT + `jti` revocation, `HttpOnly` cookie + CSRF double-submit, Redis Lua rate limiting, request-body caps, structured JSON logging with secret scrubbing, Haversine ETA, group orders, preference memory, durable `order_events`, and distributed ZSET SSE connection leases). Service guide: [commerce-api/README.md](commerce-api/README.md).

---

## MCP Server

`mcp-server/` runs `FastMCP` (`stateless_http=True`) over Streamable HTTP at `/mcp` (`protocol=2025-11-25`) with DNS rebinding protection (`MCP_ALLOWED_HOSTS`) and Bearer-token authentication (`Authorization: Bearer tg_mcp_*`).

External client configuration example:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://127.0.0.1:8001/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_MCP_TOKEN"
      }
    }
  }
}
```

Non-tool authenticated routes (`mcp-server/app/actions.py`, excluded from `tools/list` so the LLM cannot self-approve spend limits): `POST /mcp/approvals/budget-override`, `POST /mcp/approvals/high-value`, `PATCH /mcp/cart-actions/items/{item_id}`, `DELETE /mcp/cart-actions/items/{item_id}`, `DELETE /mcp/cart-actions`. Service guide: [mcp-server/README.md](mcp-server/README.md) · [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md).

---

## Genie Agent

`genie-agent/` persists conversations and Fernet-encrypted pending confirmations inside the `genie` schema, calls `mcp-server` via the official MCP Python SDK client using ephemeral per-turn tokens, streams 15 typed SSE events (`POST /api/genie/chat/stream`), enforces a deterministic zero-tool confirmation gate, and supports multilingual/Hinglish and preference-memory context framed inside `<untrusted_tool_data>` / `<untrusted_preference_data>`. Service guide: [genie-agent/README.md](genie-agent/README.md).

---

## Available MCP Tools

Exactly eight typed MCP tools are registered in `mcp-server/app/tools/`:

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search restaurants by city, cuisine, diet, price, rating, ETA, and open status (closed excluded by default) |
| `get_menu` | Retrieve restaurant menus with filters while preserving `null`/unknown dietary and allergen metadata |
| `add_to_cart` | Add dishes with backend-enforced dietary, allergen, unknown-metadata, availability, and single-restaurant checks |
| `view_cart` | View the authenticated user's cart, server-computed fees/totals, ETA, and approval requirements |
| `preview_order` | Revalidate the cart and issue a single-use expiring `confirmation_id` with required approval steps |
| `place_order` | Atomically place an order with an approved `confirmation_id` (no approval booleans accepted) |
| `track_order` | Retrieve user-owned order status, immutable item snapshots, ETA, and status history |
| `cancel_order` | Cancel an eligible user-owned order prior to `OUT_FOR_DELIVERY` |

---

## API Reference

### Commerce API (`commerce-api`)

| Group | Routes |
| --- | --- |
| **Health** | `GET /health`, `GET /api/health/database` |
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| **MCP & Eval Tokens** | `POST/GET /api/auth/mcp-tokens`, `DELETE /api/auth/mcp-tokens/{token_id}`, `POST /api/eval/token` (`201`) |
| **Internal** | `POST /internal/auth/resolve-mcp-token` (`X-Internal-Service-Secret`) |
| **Profile** | `GET /api/profile`, `PATCH /api/profile` |
| **Catalog & Suggestions** | `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/suggestions` |
| **Cart** | `GET /api/cart`, `POST /api/cart/items`, `PATCH/DELETE /api/cart/items/{item_id}`, `DELETE /api/cart` |
| **Checkout & Approvals** | `POST /api/checkout/preview`, `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override`, `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value`, `POST /api/checkout/place-order` |
| **Orders & SSE** | `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/orders/{order_id}/events` (SSE), `POST /api/orders/{order_id}/cancel` |
| **Preferences** | `GET/POST /api/preferences`, `PATCH/DELETE /api/preferences/{preference_id}`, `DELETE /api/preferences?scope=learned\|all`, `POST /api/preferences/sync`, `PATCH /api/preferences/settings` |
| **Group Orders** | `POST/GET /api/groups`, `GET /api/groups/{group_ref}`, `POST /api/groups/{group_ref}/invite-preview`, `POST /api/groups/{group_ref}/invite`, `DELETE /api/groups/{group_ref}/invite/{invite_id}`, `POST /api/groups/{group_ref}/join`, `DELETE /api/groups/{group_ref}/members/{member_id}`, `POST /api/groups/{group_ref}/items`, `PATCH/DELETE /api/groups/{group_ref}/items/{item_id}`, `POST /api/groups/{group_ref}/lock`, `POST /api/groups/{group_ref}/cancel`, `POST /api/groups/{group_ref}/checkout/{preview,approve-budget-override,approve-high-value,confirm}`, `GET /api/groups/{group_ref}/events` (SSE) |

### Genie Agent (`genie-agent`)

`GET /health`, `GET /health/ready`, `POST /api/genie/chat/stream` (SSE), `GET /api/genie/conversations`, `GET/PATCH/DELETE /api/genie/conversations/{conversation_id}`, `GET /api/genie/suggestions`, `POST /api/genie/stt/transcribe` (disabled unless `GENIE_STT_API_KEY` set).

FastAPI serves OpenAPI schemas at `/openapi.json` and interactive docs at `/docs` on each backend service.

---

## Testing Instructions

Always run backend tests against an isolated test database (`twiggy_genie_qa_test` or `twiggy_genie_test`)—never against `twiggy_genie`.

```powershell
# Frontend typecheck, unit tests & production build
npm --prefix web run typecheck
npm --prefix web run test
npm --prefix web run build

# Commerce API pytest suite (isolated QA stack example)
docker compose -f docker-compose.qa.yml run --rm --no-deps `
  -v "${PWD}\commerce-api\tests:/app/tests:ro" `
  -v "${PWD}\commerce-api\pytest.ini:/app/pytest.ini:ro" `
  -e DATABASE_URL=postgresql+psycopg://twiggy_qa:qa_only_local_pass_2026_isolated@qa-postgres:5432/twiggy_genie_qa_test `
  -e TEST_DATABASE_URL=postgresql+psycopg://twiggy_qa:qa_only_local_pass_2026_isolated@qa-postgres:5432/twiggy_genie_qa_test `
  -e REDIS_URL=redis://qa-redis:6379/1 `
  -e RATE_LIMIT_ENABLED=false -e ORDER_SIM_ENABLED=false `
  qa-commerce-api python -m pytest -o cache_dir=/tmp/.pytest_cache -q

# MCP Server & Genie Agent unit/validator suites
docker compose -f docker-compose.qa.yml run --rm --no-deps `
  -v "${PWD}\mcp-server\tests:/app/tests:ro" `
  -v "${PWD}\mcp-server\pytest.ini:/app/pytest.ini:ro" `
  qa-mcp-server python -m pytest -o cache_dir=/tmp/.pytest_cache -q

docker compose -f docker-compose.qa.yml run --rm --no-deps `
  -v "${PWD}\genie-agent\tests:/app/tests:ro" `
  -v "${PWD}\genie-agent\pytest.ini:/app/pytest.ini:ro" `
  -e GENIE_DATABASE_URL=postgresql+psycopg://twiggy_qa:qa_only_local_pass_2026_isolated@qa-postgres:5432/twiggy_genie_qa_test `
  qa-genie-agent python -m pytest -o cache_dir=/tmp/.pytest_cache -q

# Deterministic evaluation & safety suites
python -m pytest evaluations/tests/test_error_classification.py -q
python -m evaluations.run_adversarial

# Playwright E2E against isolated QA web (:5175)
$env:E2E_WEB_URL = "http://127.0.0.1:5175"
npx --prefix web playwright test e2e/g4_2_validation.spec.ts --reporter=list
```

Note: `web/package.json` does not currently include an ESLint script; static typing is enforced by `tsc --noEmit` and `tsc -b`. See [evaluations/README.md](evaluations/README.md) for the 40-intent evaluation runner.

---

## Docker Build and Local Container Execution

All four application containers use multi-stage or minimal Alpine images, run as non-root (`appuser` or UID `101`), drop all Linux capabilities (`cap_drop: ["ALL"]`), enforce `no-new-privileges:true`, expose healthchecks, and bind host ports strictly to `127.0.0.1`.

```powershell
# Isolated QA stack (ports 5434/6380/8200/8201/8202/5175)
$env:QA_ORDER_SIM_ENABLED = "true"
docker compose -f docker-compose.qa.yml up -d --build --wait
```

`web/Dockerfile` unpins `nginx` from the upstream `nginxinc/nginx-unprivileged:1.28-alpine` `/etc/apk/world` file, drops four unused dynamic modules (`geoip`, `image-filter`, `njs`, `xslt`), and upgrades Alpine `3.23` security packages (`nginx-1.28.3-r12`, `31` packages, `106 MB`).

---

## Security and Privacy Architecture

- **Authentication & Sessions:** Argon2id password hashing; PyJWT with DB-backed `jti` revocation; `HttpOnly; SameSite` session cookie + `X-CSRF-Token` double-submit header; raw JWT held strictly in JS memory (never `localStorage`/`sessionStorage`).
- **Opaque Token Hygiene:** `tg_mcp_*`, `tg_conf_*`, `tg_inv_*`, and `tg_grp_*` tokens are stored exclusively as SHA-256 hashes; pending Genie `confirmation_id` values are Fernet-encrypted at rest.
- **Deterministic AI Safety:** Allergen, `NULL`-allergen, dietary, closed-restaurant, fee-inclusive budget, `> ₹2,000` high-value approval, and confirmation-replay protections run in `commerce-api`. Restaurant descriptions and preference memory values are isolated as untrusted data.
- **Fail-Closed Production Startup:** All three backend services execute `validate_production_safety()` when `APP_ENV=production`, rejecting `LOG_LEVEL=DEBUG`, weak/placeholder secrets, loopback or weak-password `DATABASE_URL`, wildcard or `http://` `CORS_ORIGINS`, missing `REDIS_URL`, `COOKIE_SECURE=false`, `ORDER_SIM_ENABLED=true`, and unlicensed free-tier Open-Meteo usage.
- **Log Redaction:** All three backend loggers scrub opaque tokens, `gsk_*`, `sk-*`, `AIza*`, `AQ.*`, JWTs (`eyJ...`), `Bearer` headers, and PostgreSQL/Redis URL credentials.
- **Transport & Edge:** DNS rebinding protection on `/mcp`, `server_tokens off`, `client_max_body_size 1m`, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy` on HTML, API, and static asset responses. Enable `Strict-Transport-Security` at the TLS-terminating production ingress.

---

## Configuration Reference

| Scope | Key Variables | Default (Dev) | Production Requirement |
| --- | --- | --- | --- |
| **Shared** | `APP_ENV`, `LOG_LEVEL`, `REDIS_URL`, `REDIS_MAX_CONNECTIONS`, `DEFAULT_TIMEZONE` | `development`, `INFO`, `redis://redis:6379/0`, `50`, `Asia/Kolkata` | `production`, `INFO`+, `rediss://...`, `5–200`, IANA TZ |
| **Commerce API** | `DATABASE_URL`, `COMMERCE_UVICORN_WORKERS` (`UVICORN_WORKERS`), `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, `JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `CORS_ORIGINS`, `ORDER_SIM_ENABLED`, `WEATHER_ENABLED`, `WEATHER_LICENSE_ACKNOWLEDGED`, `OPEN_METEO_API_KEY`, `ORDER_SSE_*` | local PG, `1`, `5`, `10`, `10`, required, required, `false`, `lax`, `http://localhost:5173`, `true`, `true`, `false`, empty | Non-loopback TLS PG + strong password, tune workers/pools `< 80%` PG `max_connections`, >=32-char secrets, `true`, `lax`/`strict`/`none`, `https://...`, **`false`**, **`false`** (unless licensed) |
| **MCP Server** | `COMMERCE_API_BASE_URL`, `MCP_UVICORN_WORKERS` (`UVICORN_WORKERS`), `MCP_CORS_ORIGINS`, `MCP_ALLOWED_HOSTS`, `MCP_ENABLE_DNS_REBINDING_PROTECTION`, `MCP_RATE_LIMIT_PER_MINUTE` | `http://commerce-api:8000`, `1`, localhost origins, localhost hosts, `true`, `120` | Non-localhost URL, `1+`, `https://...`, exact prod hostname, `true` |
| **Genie Agent** | `GENIE_DATABASE_URL`, `GENIE_UVICORN_WORKERS` (`UVICORN_WORKERS`), `GENIE_DB_POOL_SIZE`, `GENIE_DB_MAX_OVERFLOW`, `GENIE_DB_POOL_TIMEOUT_SECONDS`, `GENIE_DB_SCHEMA`, `GENIE_ENCRYPTION_KEY`, `MCP_SERVER_URL`, `GENIE_LLM_PROVIDER`, `GENIE_LLM_BASE_URL`, `GENIE_LLM_API_KEY`, `GENIE_LLM_MODEL`, `GENIE_STT_API_KEY` | local PG, `1`, `5`, `10`, `10`, `genie`, required Fernet key, `http://mcp-server:8001/mcp`, `openai_compatible`, OpenAI URL, empty, `gpt-4o-mini`, empty | Non-loopback TLS PG, tune workers/pools, valid Fernet key, non-localhost MCP URL, paid/higher-TPM LLM key, blank STT unless approved |
| **Web (Build / Runtime)** | `VITE_COMMERCE_API_URL`, `VITE_GENIE_AGENT_URL`, `VITE_STT_ENDPOINT`, `CSP_CONNECT_ORIGINS` | `http://localhost:8000`, `http://localhost:8002`, empty, `http://localhost:8000 http://localhost:8002` | Exact public `https://` URLs (or same-origin proxy); explicit space-separated API/SSE origins (empty = `'self'` only; no wildcards) |

See [.env.example](.env.example) for the complete variable list and [PERFORMANCE_CONFIGURATION_GUIDE.md](qa/results/production_completion/PERFORMANCE_CONFIGURATION_GUIDE.md) for worker and PostgreSQL pool sizing formulas.

---

## Troubleshooting

- **`llm_configured: false`:** Set `GENIE_LLM_API_KEY` (or `LLM_API_KEY`) without placeholder text and recreate `genie-agent`.
- **Startup fails with `Unsafe production configuration`:** Check the reported variable names (secrets are never printed) against the [Configuration Reference](#configuration-reference).
- **Empty restaurant catalog:** Confirm `data/raw/twiggy_genie_v1/` exists and run `python -m app.scripts.seed_dataset`.
- **MCP returns HTTP `421`:** Add the client's exact hostname to `MCP_ALLOWED_HOSTS`; keep `MCP_ENABLE_DNS_REBINDING_PROTECTION=true`.
- **LLM HTTP `429`:** Free-tier provider quotas saturate quickly during multi-tool turns; configure a paid/higher-TPM tier before multi-user traffic.
- **No Hindi TTS voice:** OS voice availability varies; the UI displays an honest warning while keeping full text readable.

---

## Known Limitations

- **Live LLM quota:** Free-tier Gemini HTTP `429` limits throughput; Intent #40 and live browser Journey D remain blocked pending paid/refreshed quota.
- **Physical voice hardware:** Automated unit and NLU tests pass, but human mic/speaker verification on Chrome, Edge, Android Chrome, and iOS Safari remains pending.
- **Cursor Desktop MCP:** `Cursor.exe` was not present on the audit workstation (MCP Inspector and Python SDK `2025-11-25` passed).
- **External penetration test:** Scope is documented in [qa/results/g4_3/pentest_scope.md](qa/results/g4_3/pentest_scope.md); third-party testing has not been executed.
- **Open-Meteo commercial licensing:** Free `api.open-meteo.com` is non-commercial (CC BY 4.0); keep `WEATHER_ENABLED=false` in commercial production unless licensed.
- **Payments & group bill splitting:** Not implemented.
- **Linting script:** `web/package.json` currently has no ESLint script (TypeScript strict checks run via `tsc`).
- **Toast position on mobile `/genie`:** Global `mobileOffset={{ top: 128 }}` clears `<AppHeader>`'s two-row mobile nav bar on all subpages, briefly overlapping non-interactive greeting text on the shorter `56px` mobile Genie header.

---

## Release-Readiness Status

Audit evidence lives under [qa/results/production_completion/](qa/results/production_completion/).

- **Codebase decision:** **`CONDITIONALLY READY`** (see [CODE_READINESS_REPORT.md](qa/results/production_completion/CODE_READINESS_REPORT.md) for the exact latest test, Trivy, Playwright, load, and security audit results).
- **No production deployment has been executed.**

---

## Deployment Prerequisites

Before deploying independently, the owner must:

1. Select and provision hosting, domains, TLS 1.2+/1.3 ingress with HSTS, managed PostgreSQL `18.6` (`sslmode=require`), managed Redis `7+` (`rediss://`), secret manager, and monitoring/alerting ([docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md](docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md)).
2. Rebuild `web` with production `VITE_*` URLs, push all four images to a private registry, deploy by immutable `@sha256:` digest, and re-run Trivy on the pushed digests.
3. Set `APP_ENV=production`, `ORDER_SIM_ENABLED=false`, `WEATHER_ENABLED=false` (unless licensed), `COOKIE_SECURE=true`, and unique production secrets.
4. Capture and verify a database backup, then run `alembic upgrade head` for both `commerce-api` (`0005_order_events`) and `genie-agent` (`g001_genie_initial`) ([docs/G4_2_DATABASE_RELEASE_RUNBOOK.md](docs/G4_2_DATABASE_RELEASE_RUNBOOK.md)).
5. Provision sufficient LLM quota, complete live Intent #40 / Journey D, physical voice acceptance (or voice-beta waiver), Cursor verification (if required), and an authorized staging penetration test.

---

## License

License: Not specified. No license has been granted.

Dataset files (`twiggy_genie_v1`) are excluded from version control and remain subject to their source distribution terms.
