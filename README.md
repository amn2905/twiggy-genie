# Twiggy Genie

Order food through natural-language conversations with AI assistants using the Model Context Protocol (MCP).

Twiggy Genie separates conversational AI from commerce enforcement. Users interact with the Genie web assistant or any compatible MCP client (such as Cursor, Claude Desktop via a bridge, or MCP Inspector), while dietary restrictions, allergen checks, unknown-metadata rejection, budget overrides, high-value approvals (`> ₹2,000`), and confirmation validation are enforced deterministically by the backend Commerce API and PostgreSQL.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL 18.6](https://img.shields.io/badge/PostgreSQL-18.6-4169E1?logo=postgresql&logoColor=white)
![MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP%20(%2Fmcp)-111827)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

> **Status:** Active local development prototype. All five local Docker Compose services (`postgres`, `commerce-api`, `mcp-server`, `genie-agent`, `web`), the isolated evaluation stack (`docker-compose.eval.yml`), Groq Cloud OpenAI-compatible LLM integration, voice STT/TTS browser controls, group ordering, and Open-Meteo suggestions are implemented and verified locally. Hosted cloud deployment, manual microphone/speaker hardware testing, and a post-hardening 40-intent LLM rerun remain pending (see [Limitations and Roadmap](#limitations-and-roadmap)).

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [MCP Integration](#mcp-integration)
- [Security and Safety](#security-and-safety)
- [Screenshots and UI](#screenshots-and-ui)
- [Getting Started](#getting-started)
- [Evaluation and Testing](#evaluation-and-testing)
- [API Reference](#api-reference)
- [Evaluation Usage Example](#evaluation-usage-example)
- [Deployment](#deployment)
- [Limitations and Roadmap](#limitations-and-roadmap)
- [Contributing, License, and Acknowledgements](#contributing-license-and-acknowledgements)

## Overview

Twiggy Genie is organized as a single monorepo containing four runnable application services plus PostgreSQL and an isolated evaluation framework:

| Component | Path | Default Port | Role |
| --- | --- | --- | --- |
| **Web App** | `web/` | `5173` | Standalone React + Vite SPA for Genie streaming chat, voice controls, restaurant/menu browsing, live cart, group order rooms, order tracking, and profile/settings. |
| **Genie Agent** | `genie-agent/` | `8002` | FastAPI conversational agent that owns conversation persistence (`genie` schema, 4 tables), talks to the configured LLM via a provider-independent adapter, and calls `mcp-server` through the official MCP Python SDK client. |
| **MCP Server** | `mcp-server/` | `8001` | Stateless Starlette host mounting the official MCP Python SDK (`FastMCP`, `stateless_http=True`) at `/mcp`. Exposes exactly eight typed ordering tools plus authenticated non-tool approval/cart-action routes. Zero direct database access. |
| **Commerce API** | `commerce-api/` | `8000` | Authoritative FastAPI service owning business logic, guardrails, authentication, tokens, catalog, ETA estimation, carts, checkout confirmations, dual approvals, group orders, weather/time suggestions, and order lifecycle simulation (`public` schema, 16 tables). |
| **PostgreSQL** | Docker `postgres:18.6` | `5432` | Relational store hosting `public` (Commerce) and `genie` (Agent) schemas with independent Alembic version tables (`alembic_version` and `genie.alembic_version_genie`). Neon-compatible via `DATABASE_URL` (`sslmode=require`). |

Unlike a conventional ordering app, there is no separate simulated ordering path for the built-in AI assistant: Genie uses the same `/mcp` Streamable HTTP tools exposed to external MCP clients, authenticated per turn with a short-lived user-scoped Bearer token.

For deeper component details, see [ARCHITECTURE.md](ARCHITECTURE.md), [commerce-api/README.md](commerce-api/README.md), [mcp-server/README.md](mcp-server/README.md), [genie-agent/README.md](genie-agent/README.md), [web/README.md](web/README.md), and [evaluations/README.md](evaluations/README.md).

## Key Features

1. **Natural-language food discovery and ordering:** Interprets open-ended requests (cravings, cuisine, budget, ETA, dietary needs, quantities, substitutions, follow-up references like `"make it two"` or `"the second one"`) via LLM tool calling and compact conversation reference tracking (`context_json`) rather than a fixed command dictionary.
2. **MCP-based restaurant and menu discovery:** Uses `search_restaurants` and `get_menu` over Streamable HTTP against the `twiggy_genie_v1` dataset (120 restaurants, 3,000 dishes), preserving unknown/`null` dietary and allergen metadata instead of assuming items are safe.
3. **Live cart management:** Single-restaurant cart enforcement, quantity updates (`1..50`), removal, clearing, server-computed subtotal/delivery fee/service fee/ETA, and real-time backend guardrail validation on every mutation.
4. **Order preview and explicit confirmation:** `preview_order` revalidates the cart and mints an expiring, single-use `confirmation_id` (stored only as a SHA-256 hash in PostgreSQL and Fernet-encrypted at rest in `genie.pending_order_actions`). Direct LLM calls to `place_order` are blocked; final placement requires explicit user confirmation.
5. **Diet and allergen safety enforcement:** Backend guardrails enforce `veg`, `nonveg`, `jain`, and `eggetarian` diets, user allergen exclusions, closed-restaurant blocking, and dish-availability checks. Missing or non-array allergen metadata and unknown dietary classifications are conservatively rejected.
6. **Independent budget and high-value order approvals:** Exceeding a user's saved `default_budget` requires an explicit per-order budget-override approval. Exceeding `HIGH_VALUE_ORDER_THRESHOLD_INR` (default `₹2,000`) independently requires a separate high-value approval. If both conditions apply, both approvals are required; LLM-supplied approval flags are ignored.
7. **Order tracking and cancellation:** Tracks orders through `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` with an optional background status simulator (`ORDER_SIM_ENABLED`), immutable item snapshots, status history, and user-scoped cancellation prior to `OUT_FOR_DELIVERY`.
8. **English, Hindi, and Hinglish interaction preferences:** Persists `preferred_language` (`auto`, `en`, `hi`, `hinglish`) on `user_profiles` via `PATCH /api/profile`. In `auto` mode, script and discourse-marker detection mirrors the user's message style. *Caveat:* auto-mode replies on Hinglish prompts can occasionally drift back to English depending on the LLM output.
9. **Two-way voice conversation (speech input + automatic spoken responses):** Toggle between **Voice Mode** and **Text Mode** directly in Genie's header. `WebSpeechAdapter` uses index-keyed finalized segments (preventing duplicate concatenation or overwritten finalized words), full lifecycle handling (`onstart`, `onspeechstart`, `onspeechend`, `onresult`, `onerror`, `onend`), live waveform feedback, unfinalized-stop preservation, and an editable transcript field showing original heard text when modified. Optional server-side multilingual STT (`POST /api/genie/stt/transcribe`, OpenAI/Whisper-compatible via `GENIE_STT_*`) stays disabled unless configured and requires explicit per-user audio-upload consent; raw audio is never stored. `SpeechController` provides an ordered, deduplicated sentence queue with smart `en-IN`/`hi-IN` voice selection, pause/resume/stop/replay, immediate interruption when speaking again, and honest fallbacks when a voice or autoplay permission is unavailable. **Text Mode** stays silent unless the user clicks Listen. Low- or missing-confidence voice confirmations (`null` or `< 0.70`) always fail closed to `AMBIGUOUS`. *Caveat:* `SpeechRecognition` is primarily supported in Chromium browsers over HTTPS/`localhost`, Hinglish accuracy/pronunciation depends on OS/browser voices (unless a server STT provider is configured), and physical microphone/speaker hardware testing remains pending.
10. **Group ordering through shareable invitations:** Hosts create shared rooms, issue hashed expiring/usage-limited invite links (`tg_inv_...` placed strictly in URL hash fragments `#invite=...`), let authenticated users or scoped guests (`X-Group-Member-Token`) add dishes checked against each member's own diet/allergens, stream updates via SSE (`GET /api/groups/{ref}/events`), lock the room, complete consolidated budget/high-value approvals, and place one consolidated order. Payment splitting is not implemented.
11. **Time- and weather-aware food suggestions:** `GET /api/suggestions` (proxied by Genie at `GET /api/genie/suggestions`) combines city-local meal period (`Asia/Kolkata` for dataset cities) with Open-Meteo current weather as soft ranking signals over real guardrail-filtered dishes. Reports honest `source` values (`open_meteo_live`, `open_meteo_cache`, `stale_cache`, `unavailable`); cities without verified centroids or user coordinates return `unavailable`.
12. **Streaming responses, structured food cards & safe Markdown:** `POST /api/genie/chat/stream` emits the 15 typed SSE events (`conversation.created`, `message.started`, `message.delta`, `agent.status`, `tool.started`, `tool.completed`, `tool.failed`, `clarification.required`, `order.preview`, `approval.required`, `order.confirmation.required`, `order.placed`, `order.cancelled`, `error`, `message.completed`). Completed messages include authoritative `response_type`, concise `speech_text`, `response_language`, `structured_data`, and `suggested_actions` derived strictly from verified MCP tool results (never parsed from untrusted LLM text). The UI renders sanitized GFM Markdown (`remark-gfm`, no raw HTML) with a streaming table stabilizer, customer-friendly restaurant/dish/menu/similar/cart/order cards with conservative allergen wording, and a **collapsed-by-default** friendly `ToolExecutionTrace`.

13. **Persistent preference memory (G2):** Learns recurring cuisines, dishes, restaurants, spending range, spice level, ordering time window, and explicit portion preferences strictly from completed (`DELIVERED`) orders (`>= 2` orders; cancelled orders excluded). Users can view, add, edit, delete, clear learned/all records, or pause learning in **Settings → Genie preference memory** or via natural language in chat. Dietary/allergen restrictions always take precedence over stored preferences, and stored values are isolated inside `<untrusted_preference_data>`. See [docs/PREFERENCE_MEMORY.md](docs/PREFERENCE_MEMORY.md).
14. **Authenticated live order tracking (G3):** Replaces 5-second polling with an authenticated Fetch-SSE stream (`GET /api/orders/{order_id}/events`) backed by a durable PostgreSQL `order_events` table (`0005_order_events`, monotonic `BIGSERIAL` sequence + unique `history_id`) and Redis Pub/Sub cross-instance live wakeup (`twiggy:order_events`). Supports `Last-Event-ID` replay, heartbeats, deduplication, out-of-order rejection, bounded exponential backoff, 10s visible-tab REST fallback, terminal auto-closure, and in-place updates on both `/orders/:orderId` and active Genie chat `OrderStatusCard` widgets without duplicate messages. See [docs/ORDER_TRACKING.md](docs/ORDER_TRACKING.md).

See [docs/ADVANCED_CONVERSATIONAL_FEATURES.md](docs/ADVANCED_CONVERSATIONAL_FEATURES.md) for implementation details on NLU, voice, Hinglish, group ordering, and contextual suggestions.

## Architecture

### System Architecture

```mermaid
flowchart LR
    Browser["Web App (React + Vite, :5173)"]
    ExtClient["External MCP Client (Cursor / Inspector / Eval)"]
    Agent["Genie Agent (FastAPI, :8002)"]
    MCP["MCP Server (FastMCP /mcp, :8001)"]
    API["Commerce API (FastAPI, :8000)"]
    DB[("PostgreSQL 18.6 (:5432)")]
    LLM["External LLM Provider (OpenAI-compatible API)"]
    Weather["Open-Meteo API (Forecast, CC BY 4.0)"]

    Browser -->|"HTTPS/HTTP + Bearer JWT (REST & SSE)"| API
    Browser -->|"HTTPS/HTTP + Bearer JWT (SSE Chat & Suggestions)"| Agent
    Agent -->|"Tool-calling & streaming completions"| LLM
    Agent -->|"JWT check & ephemeral MCP token bridge"| API
    Agent -->|"Official MCP SDK Client (/mcp) + Non-tool actions"| MCP
    ExtClient -->|"Streamable HTTP (/mcp) + Bearer tg_mcp_*"| MCP
    MCP -->|"Token resolve (X-Internal-Service-Secret) & User Bearer REST"| API
    API -->|"SQLAlchemy 2.0 (public schema, 16 tables)"| DB
    Agent -->|"SQLAlchemy 2.0 (genie schema, 4 tables)"| DB
    API -.->|"Optional weather fetch (no API key)"| Weather
```

### Architectural Boundaries

- **Frontend isolation:** The React web app never connects directly to PostgreSQL or the MCP server, and never holds LLM keys, internal secrets, or raw MCP tokens.
- **Official MCP client path:** Genie executes restaurant discovery, menu lookup, cart additions, cart viewing, previews, order placement, tracking, and cancellation through `mcp-server` using the official MCP Python SDK client.
- **Stateless MCP delegation:** `mcp-server` has zero database access and delegates token introspection (`POST /internal/auth/resolve-mcp-token`) and all domain rules to `commerce-api`.
- **Single source of truth:** Business rules, pricing, dietary/allergen guardrails, dual approval state, and confirmation consumption live exclusively in `commerce-api`.
- **Strict user scoping:** Every cart, confirmation, order, conversation, and MCP token belongs to an authenticated user; no MCP tool accepts `user_id` or approval-bypass flags.

### Order Confirmation and Dual Approval Flow

```mermaid
sequenceDiagram
    participant U as User (Web App)
    participant G as Genie Agent (:8002)
    participant M as MCP Server (:8001)
    participant C as Commerce API (:8000)

    U->>G: POST /api/genie/chat/stream (Bearer JWT)
    G->>C: Mint 10-min MCP token (in RAM only)
    G->>M: preview_order (Streamable HTTP /mcp)
    M->>C: POST /api/checkout/preview
    C-->>M: confirmation_id (SHA-256 stored) + approval flags
    M-->>G: Preview summary
    Note over G: Encrypts confirmation_id (Fernet); emits safe ref_* only
    G-->>U: SSE approval.required / order.confirmation.required
    opt Total > default_budget
        U->>G: Explicit budget-override approval
        G->>M: POST /mcp/approvals/budget-override
        M->>C: Record budget approval on confirmation
    end
    opt Total > INR 2,000
        U->>G: Explicit high-value approval
        G->>M: POST /mcp/approvals/high-value
        M->>C: Record high-value approval on confirmation
    end
    U->>G: Explicit final confirmation
    G->>M: place_order (confirmation_id)
    M->>C: POST /api/checkout/place-order (atomic)
    C-->>M: Order created (confirmation consumed)
    M-->>G: Order detail
    G-->>U: SSE order.placed (revokes ephemeral MCP token)
```

## Technology Stack

| Category | Technologies Used |
| --- | --- |
| **Frontend** | React `18.3`, Vite `6.2`, TypeScript `5.7`, Tailwind CSS `3.4`, Radix UI / shadcn-style components, Lucide React, React Router `7`, TanStack Query `5`, Zustand `5`, Framer Motion, React Hook Form, Zod, Sonner, `react-markdown` |
| **Backend** | Python `3.12` (Docker `python:3.12-slim`), FastAPI, Starlette, Uvicorn, Pydantic v2, `pydantic-settings`, `httpx` |
| **AI & LLM** | Provider-independent OpenAI-compatible HTTP adapter (verified live against **Google Gemini** `gemini-3.5-flash-lite` with `extra_content`/`thought_signature` preservation and **Groq Cloud** `openai/gpt-oss-120b`; supports OpenAI, OpenRouter, and compatible APIs), Fetch SSE streaming, semantic zero-tool confirmation gate |
| **MCP** | Official MCP Python SDK (`mcp>=1.9.0,<2.0.0`, `1.30.0` installed in containers), `FastMCP` Streamable HTTP transport (`stateless_http=True`), endpoint `/mcp` |
| **Database** | PostgreSQL `18.6` (Docker locally, Neon-compatible in production), SQLAlchemy `2.0`, Alembic, `psycopg[binary]` v3 |
| **Auth & Security** | Argon2id (`argon2-cffi`), PyJWT (`HS256`/`HS384`/`HS512`) with DB-backed `jti` revocation, SHA-256-hashed opaque Bearer tokens (`tg_mcp_*`), invite/guest tokens (`tg_inv_*`, `tg_grp_*`), and confirmation IDs (`tg_conf_*`), Fernet (`cryptography`) at-rest encryption, DNS rebinding protection |
| **Infrastructure** | Docker, Docker Compose (`docker-compose.yml` and `docker-compose.eval.yml`), Nginx (serving built SPA in `web` container) |
| **Testing & Eval** | `pytest`, `pytest-asyncio`, `httpx`, Vitest, React Testing Library, Playwright (Chromium), custom evaluation/adversarial/performance suite (`evaluations/`) |
| **External APIs** | Configured OpenAI-compatible LLM endpoint; Open-Meteo Forecast API (optional, no key, non-commercial free tier, CC BY 4.0 attribution) |

## MCP Integration

`mcp-server` exposes **exactly eight** MCP tools over Streamable HTTP at `POST`/`GET`/`DELETE /mcp`. Every request requires `Authorization: Bearer <YOUR_MCP_TOKEN>` and is re-validated against `commerce-api`'s internal endpoint `POST /internal/auth/resolve-mcp-token` (requiring `X-Internal-Service-Secret`).

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Discover restaurants with optional filters (`city`, `cuisine`, `diet`, `max_price`, `min_rating`, `max_delivery_eta`, `is_open`, `limit`); excludes closed restaurants by default |
| `get_menu` | Retrieve restaurant menus (`restaurant_id`, `max_price`, `diet`, `max_spice`, `exclude_allergens`); preserves `null`/unknown dietary and allergen metadata verbatim |
| `add_to_cart` | Add dishes (`dish_id`, `quantity`) with backend-enforced dietary, allergen, unknown-metadata, availability, and single-restaurant cart checks |
| `view_cart` | Inspect current user's cart items, server-computed fees/totals, ETA, and approval flags |
| `preview_order` | Revalidate the cart and generate a single-use expiring `confirmation_id` with required approval steps |
| `place_order` | Atomically place an explicitly confirmed order using `confirmation_id` (no approval booleans accepted) |
| `track_order` | Retrieve user-owned order status, item snapshots, ETA, and status history |
| `cancel_order` | Cancel an eligible user-owned order (before `OUT_FOR_DELIVERY`) |

### Separation of Non-Tool Authenticated Routes

To keep `tools/list` strictly limited to the eight required tools and prevent the LLM from directly approving spend limits or high-value orders, `mcp-server/app/actions.py` mounts five Bearer-authenticated **non-tool** routes outside the MCP tool registry:

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/mcp/approvals/budget-override` | Record explicit user-approved per-order budget override |
| `POST` | `/mcp/approvals/high-value` | Record explicit user-approved `> ₹2,000` confirmation |
| `PATCH` | `/mcp/cart-actions/items/{item_id}` | Update cart item quantity (`1..50`) |
| `DELETE` | `/mcp/cart-actions/items/{item_id}` | Remove a single item from the cart |
| `DELETE` | `/mcp/cart-actions` | Clear the active cart |

Health routes: `GET /health` and `GET /ready` (probes `commerce-api`).

### Connecting External MCP Clients

After obtaining a `tg_mcp_*` Bearer token (see [Evaluation Usage Example](#evaluation-usage-example) or `POST /api/auth/mcp-tokens`), configure your client to connect over Streamable HTTP:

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

For MCP Inspector (`@modelcontextprotocol/inspector@2.x` requires Node `>=22.23.4`), choose **Streamable HTTP**, URL `http://localhost:8001/mcp`, and header `Authorization: Bearer <YOUR_MCP_TOKEN>`. For stdio-only desktop clients such as Claude Desktop, see the `mcp-remote` example in [mcp-server/README.md](mcp-server/README.md). For canonical error codes, see [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md).

## Security and Safety

### Implemented Safeguards

- **Password hashing:** Argon2id via `argon2-cffi`.
- **JWT & opaque token security:** Short-lived JWTs revoked by `jti` on `POST /api/auth/logout`. Opaque `tg_mcp_*` Bearer tokens, `tg_conf_*` confirmation IDs, `tg_inv_*` group invites, and `tg_grp_*` guest tokens are returned once and persisted strictly as SHA-256 hashes.
- **Browser session handling:** `web/` stores the short-lived JWT in `sessionStorage` only (never `localStorage`, no raw MCP tokens, no LLM keys). `POST` bodies keep invite preview tokens out of URLs, and invite links use `#invite=...` URL hash fragments so tokens do not leak to `Referer` headers or server access logs.
- **At-rest secret encryption & ephemeral MCP bridge:** Genie mints a 10-minute MCP Bearer token per chat request, holds it only in server RAM, and revokes it in `finally:`. Pending `confirmation_id` values are Fernet-encrypted in `genie.pending_order_actions` and replaced with opaque `ref_*` references before reaching the LLM, SSE events, or logs.
- **Zero-trust backend guardrails:** Dietary (`veg`, `jain`, `eggetarian`, `nonveg`), allergen, unknown-metadata (`SQL NULL` and non-array JSONB conservatively rejected), closed-restaurant, unavailable-dish, and server-authoritative pricing checks execute exclusively inside `commerce-api`.
- **Deterministic confirmation gate:** Direct LLM calls to `place_order` are blocked. Natural-language confirmation replies pass a semantic classifier, then must satisfy deterministic state, expiration, fingerprint, approval, confidence (`>= 0.85`), and voice STT-confidence (`>= 0.70`) invariants.
- **Dual independent approvals:** Saved `default_budget` overrides and `> ₹2,000` high-value orders require separate server-recorded approvals bound to the exact `confirmation_id` and `quoted_total`. Replay and double-submission are prevented atomically.
- **Prompt-injection isolation:** Restaurant descriptions (including 8 prompt-injection records verified in `twiggy_genie_v1`) are returned as `untrusted_description` from MCP and framed in `<untrusted_tool_data>` inside Genie prompts; embedded instructions are ignored.
- **Structured log redaction & DNS rebinding protection:** Structured logging scrubs `tg_mcp_*`, `tg_conf_*`, `tg_inv_*`, `tg_grp_*`, `sk-*`, and `gsk_*` patterns and sensitive headers across services. `mcp-server` enables `TransportSecuritySettings` host validation (`MCP_ALLOWED_HOSTS`) by default.
- **Group order isolation:** Group members' additions are checked against each member's own diet/allergens; guests receive scoped `X-Group-Member-Token` access only and cannot touch host accounts or other groups.

### Not Yet Implemented / Future Security Hardening

- `HttpOnly; SameSite` cookie auth (currently Bearer JWT in `sessionStorage`).
- Distributed Redis-backed rate limiting (current `UserRequestLimiter` is in-process memory in `genie-agent`).
- Independent external penetration test, formal threat-model audit, and production TLS/WAF/secret-manager deployment.
- Real payment processor integration and PCI/payment-splitting controls.
- Full automated re-verification of LLM-based adversarial prompts (archived adversarial suite ran deterministic/MCP checks; LLM adversarial prompts reported `skipped_no_llm_key`).

## Screenshots and UI

No UI screenshot assets (`*.png`, `*.jpg`, `*.webp`, `*.gif`) are currently committed in this repository (only `web/public/favicon.svg` exists). Rather than linking unverified external images, below is the recommended screenshot set to capture locally under `docs/screenshots/`:

- [ ] Landing page (`/`) and restaurant discovery grid (`/restaurants`)
- [ ] Genie streaming chat with visible `ToolExecutionTrace` (`/genie`)
- [ ] Voice push-to-talk controls and language preference selector (`auto` / `en` / `hi` / `hinglish`)
- [ ] `OrderPreviewCard` showing dual independent budget and `> ₹2,000` approvals
- [ ] Live group order room with invite sharing and member diet badges (`/group/:publicId`)
- [ ] Order tracking timeline (`/orders/:orderId`) and profile dietary/allergen settings (`/profile`)

## Getting Started

### Prerequisites

| Tool | Notes |
| --- | --- |
| **Docker & Docker Compose** | Primary local runtime (verified with Docker `29.9.3`). Runs `postgres:18.6` and `python:3.12-slim` service containers. |
| **Node.js & npm** | Optional for running `web/` outside Docker (`v20.20.0` verified). Node `>=22.23.4` is required only for `@modelcontextprotocol/inspector@2.x`. |
| **Official Dataset ZIP** | `twiggy_genie_v1.zip` (excluded from Git via `.gitignore`). Extract locally before seeding. |
| **LLM API Key** | Optional for startup, required for live Genie chat. Supports OpenAI, Groq Cloud, OpenRouter, or any OpenAI-compatible API. |

### 1. Clone and Configure Environment

```powershell
git clone https://github.com/amn2905/twiggy-genie.git
cd twiggy-genie
Copy-Item .env.example .env
```

Generate strong local secrets and populate `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `INTERNAL_SERVICE_SECRET`, and `GENIE_ENCRYPTION_KEY` in `.env` (never commit `.env`):

```powershell
# Example Fernet key generator for GENIE_ENCRYPTION_KEY
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

### 2. Place the Dataset

Raw dataset files are excluded from version control (`data/raw/` is gitignored). Extract `twiggy_genie_v1.zip` locally so the directory layout matches:

```text
data/raw/twiggy_genie_v1/
├── README.md
├── restaurants.json
├── restaurants.csv
├── dishes.json
├── dishes.csv
└── intents.json
```

See [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md) for the discovered schema, quirks, closed restaurants, and prompt-injection records.

### 3. Start Services, Migrate, and Seed

```powershell
# Build and start all five local services
docker compose up -d --build postgres commerce-api mcp-server genie-agent web

# Apply Alembic migrations for both schemas (separate version tables)
docker compose exec commerce-api python -m alembic upgrade head
docker compose exec genie-agent python -m alembic upgrade head

# Seed the official dataset (idempotent: 120 restaurants, 3,000 dishes)
docker compose exec commerce-api python -m app.scripts.seed_dataset
```

### 4. Local Service URLs and Health Checks

| Service | Base URL | Health / Readiness Endpoint |
| --- | --- | --- |
| Web App | `http://localhost:5173` | `GET http://localhost:5173/healthz` |
| Commerce API | `http://localhost:8000` | `GET http://localhost:8000/health`, `GET http://localhost:8000/api/health/database` |
| MCP Server | `http://localhost:8001` (`POST /mcp`) | `GET http://localhost:8001/health`, `GET http://localhost:8001/ready` |
| Genie Agent | `http://localhost:8002` | `GET http://localhost:8002/health`, `GET http://localhost:8002/health/ready` |
| PostgreSQL | `localhost:5432` | Docker `pg_isready` healthcheck |

### Environment Variable Reference

Templates live in [.env.example](.env.example). Use placeholder values only in documentation and never commit real credentials.

#### Shared & Database

| Variable | Req | Default | Description |
| --- | --- | --- | --- |
| `APP_ENV` | Opt | `development` | Runtime environment label |
| `LOG_LEVEL` | Opt | `INFO` | Structured logging level |
| `POSTGRES_USER` | Opt | `twiggy` | Docker PostgreSQL username |
| `POSTGRES_PASSWORD` | **Req** | — | Docker PostgreSQL password (required by `docker-compose.yml`) |
| `POSTGRES_DB` | Opt | `twiggy_genie` | PostgreSQL database name |
| `POSTGRES_PORT` | Opt | `5432` | Host port mapped to PostgreSQL |
| `DATABASE_URL` | **Req** | — | SQLAlchemy PostgreSQL URL (Neon-compatible with `?sslmode=require`; auto-normalized to `postgresql+psycopg://`) |

#### Commerce API (`commerce-api`)

| Variable | Req | Default | Description |
| --- | --- | --- | --- |
| `COMMERCE_API_HOST` / `COMMERCE_API_PORT` | Opt | `0.0.0.0` / `8000` | Bind host and port |
| `JWT_SECRET_KEY` | **Req** | — | Secret key for signing user JWTs (use 32+ random bytes) |
| `JWT_ALGORITHM` | Opt | `HS256` | Allowed: `HS256`, `HS384`, `HS512` |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Opt | `60` | JWT TTL (`1–10080`) |
| `MCP_TOKEN_DEFAULT_EXPIRE_DAYS` | Opt | `30` | Default user MCP token lifetime |
| `EVAL_TOKEN_EXPIRE_HOURS` | Opt | `24` | Evaluation token lifetime (`1–168`) |
| `INTERNAL_SERVICE_SECRET` | **Req** | — | Shared secret authenticating `mcp-server` → `/internal/auth/resolve-mcp-token` |
| `CONFIRMATION_TTL_MINUTES` | Opt | `5` | Checkout confirmation expiry |
| `HIGH_VALUE_ORDER_THRESHOLD_INR` | Opt | `2000` | Threshold triggering mandatory high-value approval |
| `BASE_DELIVERY_FEE_INR` / `SERVICE_FEE_INR` | Opt | `35` / `0` | Authoritative server-side fees (INR) |
| `ETA_AVG_SPEED_KMH` / `ETA_FALLBACK_TRAVEL_MINUTES` | Opt | `25` / `15` | Delivery ETA calculation parameters |
| `ORDER_SIM_ENABLED` / `ORDER_SIM_POLL_SECONDS` | Opt | `true` / `5` | Order lifecycle simulator toggle and poll interval |
| `ORDER_SIM_*_SECONDS` | Opt | `15 / 20 / 25 / 30` | `PLACED→ACCEPTED`, `ACCEPTED→PREPARING`, `PREPARING→OUT_FOR_DELIVERY`, `OUT_FOR_DELIVERY→DELIVERED` step delays |
| `CORS_ORIGINS` | Opt | `http://localhost:5173` | Comma-separated allowed browser origins |
| `DATASET_PATH` | Opt | `./data/raw/twiggy_genie_v1` | Path to extracted dataset (`/data/raw/twiggy_genie_v1` in Docker) |
| `WEATHER_ENABLED` / `WEATHER_PROVIDER` | Opt | `true` / `open_meteo` | Contextual weather feature toggle and provider |
| `OPEN_METEO_BASE_URL` | Opt | `https://api.open-meteo.com/v1/forecast` | Open-Meteo endpoint (no API key needed) |
| `WEATHER_TIMEOUT_SECONDS` / `WEATHER_CACHE_TTL_SECONDS` | Opt | `4.0` / `900` | Weather HTTP timeout and in-memory cache TTL |

#### MCP Server (`mcp-server`)

| Variable | Req | Default | Description |
| --- | --- | --- | --- |
| `MCP_SERVER_HOST` / `MCP_SERVER_PORT` | Opt | `0.0.0.0` / `8001` | Bind host and port |
| `COMMERCE_API_BASE_URL` | Opt | `http://localhost:8000` | Upstream Commerce API URL (`http://commerce-api:8000` in Compose) |
| `INTERNAL_SERVICE_SECRET` | **Req** | — | Must match `commerce-api` |
| `MCP_REQUEST_TIMEOUT_SECONDS` | Opt | `15` | Upstream HTTP request timeout |
| `MCP_CORS_ORIGINS` | Opt | `http://localhost:5173,http://localhost:6274,http://127.0.0.1:6274` | Allowed origins (includes MCP Inspector defaults) |
| `MCP_ALLOWED_HOSTS` | Opt | `localhost:*,127.0.0.1:*,[::1]:*,mcp-server:*` | DNS rebinding allow-list; add your public host in deployments |
| `MCP_ENABLE_DNS_REBINDING_PROTECTION` | Opt | `true` | Enable `TransportSecuritySettings` host validation |

#### Genie Agent (`genie-agent`)

| Variable | Req | Default | Description |
| --- | --- | --- | --- |
| `GENIE_AGENT_HOST` / `GENIE_AGENT_PORT` | Opt | `0.0.0.0` / `8002` | Bind host and port |
| `GENIE_DATABASE_URL` | **Req** | falls back to `DATABASE_URL` | PostgreSQL URL for `genie` schema |
| `GENIE_DB_SCHEMA` | Opt | `genie` | PostgreSQL schema owned by Genie Agent |
| `GENIE_ENCRYPTION_KEY` | **Req** | — | Fernet base64 URL-safe 32-byte key for encrypting pending `confirmation_id` values |
| `MCP_SERVER_URL` | Opt | `http://localhost:8001/mcp` | Streamable HTTP MCP endpoint (`http://mcp-server:8001/mcp` in Compose) |
| `GENIE_MCP_TOKEN_TTL_MINUTES` | Opt | `10` | Lifetime of ephemeral per-turn MCP tokens |
| `GENIE_LLM_PROVIDER` (`LLM_PROVIDER`) | Opt | `openai_compatible` | LLM adapter name (blank values fall back cleanly to `LLM_*`) |
| `GENIE_LLM_BASE_URL` (`LLM_BASE_URL`) | Opt | `https://api.openai.com/v1` | OpenAI-compatible base URL (Gemini: `https://generativelanguage.googleapis.com/v1beta/openai/`, Groq: `https://api.groq.com/openai/v1`) |
| `GENIE_LLM_API_KEY` (`LLM_API_KEY`) | Opt* | empty | Provider API key (*required for live LLM chat; placeholder values treated as unconfigured) |
| `GENIE_LLM_MODEL` (`LLM_MODEL`) | Opt | `gpt-4o-mini` | Model ID (e.g., `gemini-3.5-flash-lite` on Gemini, `openai/gpt-oss-120b` on Groq) |
| `GENIE_LLM_TEMPERATURE` / `GENIE_LLM_MAX_TOKENS` | Opt | `0.2` / `1500` | Generation sampling and output-token cap |
| `GENIE_LLM_TIMEOUT` (`LLM_TIMEOUT_SECONDS`) | Opt | `60` | LLM request timeout in seconds |
| `GENIE_LLM_INPUT_COST_PER_1M` / `GENIE_LLM_OUTPUT_COST_PER_1M` | Opt | unset | Optional verified pricing used by `genie-agent` cost helpers |
| `GENIE_LLM_INPUT_PRICE_PER_1M` / `GENIE_LLM_OUTPUT_PRICE_PER_1M` / `GENIE_LLM_CACHED_INPUT_PRICE_PER_1M` | Opt | unset | Separate pricing variable names read by `evaluations/config.py` |
| `GENIE_RATE_LIMIT_PER_MINUTE` / `GENIE_MAX_CONCURRENT_PER_USER` | Opt | `30` / `3` | In-process per-user request limits |
| `GENIE_CORS_ORIGINS` (`CORS_ORIGINS`) | Opt | `http://localhost:5173` | Allowed browser origins |

#### Web App (`web`)

| Variable | Req | Default | Description |
| --- | --- | --- | --- |
| `WEB_PORT` | Opt | `5173` | Host port mapped to Nginx (`:80`) |
| `VITE_COMMERCE_API_URL` | Opt | `http://localhost:8000` | Public Commerce API URL (build-time Vite arg) |
| `VITE_GENIE_AGENT_URL` | Opt | `http://localhost:8002` | Public Genie Agent URL (build-time Vite arg) |
| `VITE_STT_ENDPOINT` | Opt | empty | Optional self-hosted STT endpoint; disables `ServerSttAdapter` when empty |

### Troubleshooting

- **`llm_configured: false` on `GET /health`:** Verify `GENIE_LLM_API_KEY` (or `LLM_API_KEY`) is set in root `.env` without placeholder text, then recreate `genie-agent` (`docker compose up -d genie-agent`). Blank `GENIE_LLM_*` values are ignored so `LLM_*` fallbacks take effect.
- **Database migrations fail on startup:** Confirm `postgres` is healthy first and run migrations separately for `commerce-api` and `genie-agent`. Current heads are `0003_group_orders_and_language` (`public`) and `g001_genie_initial` (`genie`).
- **Dataset importer finds 0 records:** Ensure `twiggy_genie_v1` is extracted directly under `data/raw/twiggy_genie_v1/` (contains `restaurants.json` and `dishes.json`). Re-running `seed_dataset` is idempotent.
- **External MCP client gets HTTP `421` / Invalid Host:** Add the client's hostname to `MCP_ALLOWED_HOSTS` instead of disabling `MCP_ENABLE_DNS_REBINDING_PROTECTION`.
- **Groq HTTP `429` rate limits:** Free-tier accounts hit `8,000 TPM` / `100 RPD` limits quickly during multi-tool turns. Genie fails fast when `Retry-After` exceeds the bounded retry window and surfaces a clear error without retrying transactional calls.

## Evaluation and Testing

### Automated Test Suites (Verified Locally)

Backend tests execute inside Docker containers against the isolated `twiggy_genie_test` database and never mutate `twiggy_genie`:

| Suite | Latest Result | Scope |
| --- | --- | --- |
| `commerce-api` (`pytest`) | **35 passed** (`20.69s`) | Auth, JWT revocation, profiles, MCP/eval tokens, guardrails, ETA search, cart, checkout, dual approvals, group orders, suggestions, migrations, importer idempotency |
| `mcp-server` (`pytest`) | **8 passed** (`3` unit + `5` E2E) | Exact 8 tools, canonical errors, log redaction, `401` auth rejections, live Streamable HTTP E2E, non-tool `/mcp/approvals/*` & `/mcp/cart-actions/*` |
| `genie-agent` (`pytest`) | **16 passed** (`14` unit + `2` E2E) | Fernet encryption, NLU/voice/multilingual helpers, confirmation gate, prompt-injection framing, mocked-LLM + real-MCP E2E (`test_llm_live.py` runs separately when a live key is configured) |
| `web` (Vitest + build) | **16 passed** (`6` files); `tsc -b && vite build` clean | SSE parser, protected routes, `OrderPreviewCard`, `ToolExecutionTrace`, voice normalization/controls, static security checks |
| `evaluations` unit tests | **4 passed** (`0.45s`) | Dataset loading, isolation guards, evaluators, reporting helpers |
| Playwright E2E (`web/e2e/`) | `app.spec.ts` **1 passed** (`2.2s`); `live_ordering.spec.ts` **1 passed** (`5.2s`) | Executed against isolated `http://localhost:5174` (`twiggy_genie_eval`) prior to commit `dc161a0`; live Groq ordering with dual approvals verified end-to-end |

Minor non-blocking warnings remain in test/build output (`StarletteDeprecationWarning` on `httpx`, `PytestDeprecationWarning` on loop scope, Vite CSS minify warning, and bundle chunk size `> 500 kB`).

### Official 40-Intent Evaluation History (Isolated `twiggy_genie_eval`)

All official intent evaluations use `docker-compose.eval.yml` (isolated ports `5433` / `8100` / `8101` / `8102` / `5174` and database `twiggy_genie_eval`). Results are preserved transparently under `evaluations/results/`:

| Run / Artifact | Config | Result | Notes |
| --- | --- | --- | --- |
| `history/pre_groq_baseline/` | No live LLM key | `6 PASS`, `0 FAIL`, `0 PARTIAL`, `34 BLOCKED` | `15.0%` overall (`100.0%` excl. blocked); deterministic intents only |
| **Pre-hardening Groq baseline** (`history/groq_run_1_baseline/`) | Pre-hardening `openai_compatible` / `openai/gpt-oss-120b` (`eval-20261222T031805Z-147a7f`) | **`40 PASS`**, `0 FAIL`, `0 PARTIAL`, `0 BLOCKED` | Historical baseline: `0` violations, `31` MCP calls, avg `1,147.33 ms`, P95 `2,323.85 ms`, `219,582` in / `26,066` out tokens, `$0.090969` list-rate equiv |
| **Post-hardening Groq bounded rerun** (`qa/results/eval_official/`) | `12d646e` / `openai/gpt-oss-120b` (`retries=0`) | `3 PASS`, `0 FAIL`, `0 PARTIAL`, `3 BLOCKED` | Stopped by Groq free-tier `429` limits (`intents 1–6`) |
| **Gemini 3.5 Flash Lite prior run** (`qa/results/eval_gemini_40/`) | `openai_compatible` / `gemini-3.5-flash-lite` (`eval-20261226T063726Z-6eceac`) | **`39 PASS`**, `1 FAIL`, `0 PARTIAL`, `0 BLOCKED` | `97.5%`, `129` MCP calls, `diet/allergen/security=0`, **`budget=1`** (Intent `#1`: `₹272 + ₹35 = ₹307 > ₹300`, no order placed) |
| **Gemini 3.5 Flash Lite audit run** (`qa/results/eval_gemini_40_audit/`) | `openai_compatible` / `gemini-3.5-flash-lite` (`eval-20261227T015504Z-c4122e`, after fee-inclusive budget guardrail) | **`40 PASS`**, `0 FAIL`, `0 PARTIAL`, `0 BLOCKED` | **`100.0%`**, **`0/0/0/0` violations**, `129` MCP calls (`3.225`/intent), avg `9,376.28 ms`, P95 `23,239.61 ms`, `1,677,382` in / `16,108` out tokens, USD cost `unavailable` (pricing env vars unset), `1` runner `429` retry (Intent `#12`); caveat: intents `[1, 15, 34, 40]` hit the 8-call turn limit and returned fallback text |

Additional suites recorded in [evaluations/results/report.md](evaluations/results/report.md):

- **Adversarial suite (`evaluations.run_adversarial`):** **19 / 19 passed** (MCP protocol `2025-11-25`, Tests A–F covering peanut/`NULL` allergen rejection, veg/jain/eggetarian checks, dual approvals and spoofed flags, prompt-injection isolation, confirmation replay/expiry/cross-user/double-place, closed restaurant `R013`, multi-turn bare `"yes"` / empty-cart guards). LLM adversarial prompts reported `skipped_no_llm_key` in the archived run.
- **Performance checks (`evaluations.run_perf` on `twiggy_genie_eval`):** restaurant search `20/20` (`123.25 rps`, avg `60.31 ms`, P95 `80.94 ms`); menu retrieval `20/20` (`170.28 rps`, avg `42.41 ms`, P95 `56.0 ms`); deterministic Genie turns `4/4` (`9.86 rps`, avg `401.78 ms`, P95 `404.67 ms`).

### Running Tests and Evaluations

```powershell
# Commerce API tests against isolated twiggy_genie_test
docker compose run --rm --no-deps `
  -v "${PWD}\commerce-api\tests:/app/tests:ro" `
  -v "${PWD}\commerce-api\pytest.ini:/app/pytest.ini:ro" `
  commerce-api python -c "import os, subprocess, sys; from sqlalchemy.engine import make_url; u = make_url(os.environ['DATABASE_URL']).set(database='twiggy_genie_test').render_as_string(hide_password=False); env = dict(os.environ, DATABASE_URL=u, TEST_DATABASE_URL=u, ORDER_SIM_ENABLED='false'); sys.exit(subprocess.call([sys.executable, '-m', 'pytest', '-o', 'cache_dir=/tmp/.pytest_cache', '-v'], env=env))"

# MCP Server unit tests
docker compose run --rm --no-deps `
  -v "${PWD}\mcp-server\tests:/app/tests:ro" `
  -v "${PWD}\mcp-server\pytest.ini:/app/pytest.ini:ro" `
  mcp-server python -m pytest -o cache_dir=/tmp/.pytest_cache tests/test_mcp_unit.py -v

# Frontend unit tests & build
npm --prefix web run typecheck
npm --prefix web run test
npm --prefix web run build

# Isolated evaluation stack (see evaluations/README.md for full steps)
docker compose -f docker-compose.eval.yml up -d --build
docker compose -f docker-compose.eval.yml exec eval-commerce-api python -m alembic upgrade head
docker compose -f docker-compose.eval.yml exec eval-genie-agent python -m alembic upgrade head
docker compose -f docker-compose.eval.yml exec eval-commerce-api python -m app.scripts.seed_dataset
python -m evaluations.run_eval
python -m evaluations.run_adversarial
python -m evaluations.run_perf
```

## API Reference

### Commerce API (`http://localhost:8000`)

| Group | Endpoints |
| --- | --- |
| **Health** | `GET /health`, `GET /api/health/database` |
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| **MCP Tokens** | `POST /api/auth/mcp-tokens`, `GET /api/auth/mcp-tokens`, `DELETE /api/auth/mcp-tokens/{token_id}` |
| **Internal (hidden)** | `POST /internal/auth/resolve-mcp-token` (requires `X-Internal-Service-Secret`) |
| **Evaluation Token** | `POST /api/eval/token` (HTTP `201`, creates a fresh isolated user per request) |
| **Profile** | `GET /api/profile`, `PATCH /api/profile` (includes `preferred_language`) |
| **Catalog & Search** | `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu` |
| **Suggestions** | `GET /api/suggestions` (time-of-day + Open-Meteo weather soft ranking) |
| **Cart** | `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart` |
| **Checkout & Approvals** | `POST /api/checkout/preview`, `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override`, `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value`, `POST /api/checkout/place-order` |
| **Orders** | `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/orders/{order_id}/events` (authenticated SSE live tracking + `Last-Event-ID` replay), `POST /api/orders/{order_id}/cancel` |
| **Preferences (JWT-only)** | `GET /api/preferences`, `POST /api/preferences`, `PATCH /api/preferences/{preference_id}`, `DELETE /api/preferences/{preference_id}`, `DELETE /api/preferences?scope=learned\|all`, `POST /api/preferences/sync`, `PATCH /api/preferences/settings` |
| **Group Orders** | `POST /api/groups`, `GET /api/groups`, `GET /api/groups/{group_ref}`, `POST /api/groups/{group_ref}/invite-preview`, `POST /api/groups/{group_ref}/invite`, `DELETE /api/groups/{group_ref}/invite/{invite_id}`, `POST /api/groups/{group_ref}/join`, `DELETE /api/groups/{group_ref}/members/{member_id}`, `POST /api/groups/{group_ref}/items`, `PATCH /api/groups/{group_ref}/items/{item_id}`, `DELETE /api/groups/{group_ref}/items/{item_id}`, `POST /api/groups/{group_ref}/lock`, `POST /api/groups/{group_ref}/cancel`, `POST /api/groups/{group_ref}/checkout/preview`, `POST /api/groups/{group_ref}/checkout/approve-budget-override`, `POST /api/groups/{group_ref}/checkout/approve-high-value`, `POST /api/groups/{group_ref}/checkout/confirm`, `GET /api/groups/{group_ref}/events` |

### Genie Agent API (`http://localhost:8002`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health`, `/health/ready` | Public | Liveness, LLM configuration, and dependency readiness |
| `POST` | `/api/genie/chat/stream` | Bearer JWT | SSE streaming conversation turn with MCP tool execution |
| `GET` | `/api/genie/conversations` | Bearer JWT | List authenticated user's conversations |
| `GET` / `PATCH` / `DELETE` | `/api/genie/conversations/{conversation_id}` | Bearer JWT | Inspect, rename, or soft-delete a user-owned conversation |
| `GET` | `/api/genie/suggestions` | Bearer JWT | Proxy contextual recommendations from Commerce API |

### Web Routes (`http://localhost:5173`)

- **Public:** `/`, `/login`, `/register`, `/group/:publicId/join`, `/group/:publicId`
- **Authenticated (`ProtectedRoute`):** `/onboarding`, `/genie`, `/restaurants`, `/restaurants/:restaurantId`, `/groups`, `/groups/create`, `/orders`, `/orders/:orderId`, `/profile`, `/settings`

Detailed schemas and examples live in [commerce-api/README.md](commerce-api/README.md), [genie-agent/README.md](genie-agent/README.md), and [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md).

## Evaluation Usage Example

The automated evaluation endpoint (`POST /api/eval/token`) requires no prior signup, creates a completely fresh isolated user and profile on every call (`veg`, `jain`, `eggetarian`, or `nonveg`), and returns **HTTP `201 Created`** with the exact response shape `{"token": "..."}`:

```powershell
# 1. Request an isolated MCP Bearer token (fictional test profile)
curl -X POST http://localhost:8000/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Lucknow","budget":500}'
```

Response (`201 Created`):

```json
{
  "token": "tg_mcp_<opaque_token_returned_once>"
}
```

Use that token as `Authorization: Bearer tg_mcp_<opaque_token_returned_once>` when connecting to `http://localhost:8001/mcp` with any Streamable HTTP MCP client (for example, initializing an MCP session via `mcp` Python SDK `streamablehttp_client`, Cursor, or MCP Inspector).

## Deployment

| Environment | Status | Configuration |
| --- | --- | --- |
| **Local Development** | Running & verified | `docker-compose.yml` (`postgres:18.6`, `commerce-api`, `mcp-server`, `genie-agent`, `web` on ports `5432`, `8000`, `8001`, `8002`, `5173`) |
| **Isolated Evaluation** | Configured & verified | `docker-compose.eval.yml` (separate container names, volume `twiggy_eval_pgdata`, DB `twiggy_genie_eval`, ports `5433`, `8100`, `8101`, `8102`, `5174`) |
| **Hosted Production** | Not yet deployed | Architecture targets Neon PostgreSQL (`?sslmode=require`), Render (backend services; set `MCP_ALLOWED_HOSTS` to the public hostname), and Vercel/static hosting (`web/`). No public production URLs are live or verified yet. |

**External Weather Terms (Open-Meteo):** The default weather provider uses Open-Meteo's free non-commercial tier (no API key; attribution `"Weather data by Open-Meteo.com (CC BY 4.0)"`). Commercial deployments must upgrade to a paid Open-Meteo subscription or self-host (AGPLv3), or set `WEATHER_ENABLED=false`.

## Limitations and Roadmap

- **Latest official 40-intent evaluations (`gemini-3.5-flash-lite`):**
  - Post-G3 run (`qa/results/eval_gemini_40_g3/`, `eval-20261227T031428Z-a0f381`): **`39 PASS, 0 FAIL, 0 PARTIAL, 1 BLOCKED`** (Intent #40 hit Gemini HTTP 429 `PROVIDER_RATE_LIMITED`; `0/0/0/0` violations; `123` MCP calls, avg `3.075`/intent; `1,538,650` input / `14,257` output tokens; avg latency `6,360.62 ms`, p95 `13,417.72 ms`; USD cost `unavailable`). Caveat: intents `[19, 20, 29, 34]` hit the 8-tool cap and emitted generic fallback text.
  - Prior post-G2 run (`qa/results/eval_gemini_40_g2/`, `eval-20261227T024228Z-d9d299`): **`40 PASS, 0 FAIL, 0 PARTIAL, 0 BLOCKED`**.
  - Pre-G2 audit run (`qa/results/eval_gemini_40_audit/`, `eval-20261227T015504Z-c4122e`): **`40 PASS, 0 FAIL, 0 PARTIAL, 0 BLOCKED`**.
- **Good-to-have status:** G1 (chat SSE), G2 (persistent preference memory — [docs/PREFERENCE_MEMORY.md](docs/PREFERENCE_MEMORY.md)), and G3 (authenticated SSE live order tracking — [docs/ORDER_TRACKING.md](docs/ORDER_TRACKING.md)) are implemented and verified on the isolated QA stack; migrations `0004_preference_memory` and `0005_order_events` have not yet been applied to the development DB (`twiggy_genie`).
- **Live order tracking limitations:** Status transitions are driven by the local simulator (no real restaurant POS or courier GPS); Redis Pub/Sub provides live wakeup only while PostgreSQL `order_events` provides durability/replay; per-user SSE connection caps are tracked per API worker process.
- **External MCP desktop UI checks:** Protocol interoperability (`2025-11-25`, 8/8 tools with typed input/output schemas) was verified directly over raw HTTP JSON-RPC and the official Python SDK; interactive Cursor / Claude Desktop / `@modelcontextprotocol/inspector@2.x` (requires Node `>=22.23.4`, local Node is `20.20.0`) sessions remain pending.
- **Voice hardware & browser support:** Real microphone/speaker testing across desktop/mobile hardware has not been performed. `SpeechRecognition` is primarily Chromium-only; Hinglish TTS voice quality varies by OS.
- **Hinglish response consistency:** Auto-mode language detection handles input well, though the LLM occasionally opens Hinglish replies in English.
- **LLM adversarial checks:** The 19/19 archived adversarial suite verifies backend/MCP guarantees deterministically; full live-LLM adversarial prompting remains to be executed and archived.
- **Hosted deployment & observability:** No live Vercel/Render/Neon deployment, centralized tracing, Prometheus/alerting stack, or Redis-backed distributed rate limiter is deployed yet.
- **Group payment splitting:** No payment processor is integrated; the host places a single consolidated order.
- **Weather city coverage:** Cities outside `DATASET_CITY_CENTROIDS` without user-provided coordinates report `source: "unavailable"`.
- **Minor build/test warnings:** Clean up `httpx` deprecation warning in Starlette test client, `pytest-asyncio` loop scope config, minor Vite CSS minify warning, and route-level code splitting for the `web/` bundle (`> 500 kB`).

## Contributing, License, and Acknowledgements

- **Contributing:** Fork the repository, create a feature branch, keep secrets out of commits (`.env` and `data/raw/` are gitignored), run the relevant isolated test suites before opening a pull request, and update documentation alongside code changes.
- **License:** No `LICENSE` file is currently present in this repository. All rights remain unspecified until a license is explicitly chosen and added.
- **Acknowledgements:**
  - [Model Context Protocol](https://modelcontextprotocol.io/) Python SDK (`FastMCP` / Streamable HTTP)
  - Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)
  - [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy](https://www.sqlalchemy.org/), [React](https://react.dev/), [Vite](https://vite.dev/), and [Tailwind CSS](https://tailwindcss.com/)
