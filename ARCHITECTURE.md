# Twiggy Genie — Architecture

> **Status:** `commerce-api`, `mcp-server` (official MCP Python SDK `1.30.0`, Streamable HTTP at `/mcp`, exact 8 tools + non-tool `/mcp/approvals/*` & `/mcp/cart-actions/*`), `genie-agent` (live LLM via Gemini/Groq OpenAI-compatible adapter, SSE streaming, multilingual English/Hindi/Hinglish NLU, semantic confirmation gate with deterministic backend authorization, context reference tracking, `genie` schema, Fernet confirmation encryption, persistent G2 preference memory), `web` (React 18 + Vite 6 + TypeScript + Tailwind CSS + TanStack Query + Zustand SPA with voice STT/TTS, language selector, contextual suggestions, collaborative group ordering pages, and G3 authenticated SSE live order tracking), and `evaluations` (isolated QA/eval stacks) are implemented. See [docs/ADVANCED_CONVERSATIONAL_FEATURES.md](docs/ADVANCED_CONVERSATIONAL_FEATURES.md), [docs/PREFERENCE_MEMORY.md](docs/PREFERENCE_MEMORY.md), and [docs/ORDER_TRACKING.md](docs/ORDER_TRACKING.md).

## 1. System Overview

Twiggy Genie is an AI-powered food ordering platform composed of **three independently runnable backend services** and **one standalone React frontend** inside a single monorepo:

1. **`commerce-api`** — Authoritative FastAPI backend owning PostgreSQL `public` schema, Alembic migrations, dataset seeding, authentication, user safety profiles, catalog search, cart state, policy enforcement, approval tracking, order lifecycle, and order status simulation.
2. **`mcp-server`** — Official MCP Python SDK server exposing **exactly eight** typed tools over **Streamable HTTP** at `/mcp`, plus authenticated non-tool routes (`/mcp/approvals/*`, `/mcp/cart-actions/*`) so `tools/list` stays strictly at 8 tools. It has **zero direct database access** and delegates every call over HTTP to `commerce-api`.
3. **`genie-agent`** — FastAPI SSE streaming AI agent service using a configurable, provider-independent LLM adapter (OpenAI-compatible default) with native streaming tool-calling. It persists conversations in a dedicated **`genie` PostgreSQL schema** (`alembic_version_genie`), exchanges the user's JWT for a short-lived in-memory MCP bearer token (revoked in `finally:`), encrypts pending confirmation IDs at rest with **Fernet**, enforces a deterministic backend confirmation gate, and connects to `mcp-server` through the **official MCP Python SDK client**.
4. **`web`** — React + Vite + TypeScript + Tailwind CSS + shadcn/ui + Lucide icons single-page application.

```mermaid
flowchart LR
    User["User Browser"] --> Web["web (React + Vite SPA)"]
    Ext["External MCP Clients (Claude Desktop, Cursor)"] -->|"/mcp + Scoped MCP Bearer Token"| MCP["mcp-server (MCP SDK Streamable HTTP)"]
    Web -->|"REST + JWT"| API["commerce-api (FastAPI)"]
    Web -->|"SSE Stream + JWT"| Agent["genie-agent (FastAPI + LLM)"]
    Agent -->|"/mcp + User MCP Bearer Token (MCP Client)"| MCP
    MCP -->|"HTTP + Forwarded Bearer Token"| API
    API -->|"SQLAlchemy 2.0 + Alembic"| DB[("PostgreSQL 18.6 (Docker) / Neon (Prod)")]
    Agent -->|"Native Tool-Calling API"| LLM["Configured LLM Provider (OpenAI-Compatible / Gemini / Anthropic)"]
```

## 2. Service Boundaries & Ownership

| Service | Owns | Must Never Do | Local Port (Target) | Prod Target |
| --- | --- | --- | --- | --- |
| `commerce-api` | PostgreSQL schema, migrations, seeding, Argon2id password auth, JWT issuance, revocable MCP token management, policy engine, budget override & >₹2,000 approval records, cart/order/confirmation state, ETA calculation, status simulator | Call an LLM directly; trust client- or LLM-computed prices, totals, or override flags | `8000` | Render Web Service + Neon PostgreSQL |
| `mcp-server` | `/mcp` Streamable HTTP endpoint, Bearer-token validation (delegated via `/internal/auth/resolve-mcp-token`), exact 8 typed MCP tool schemas, authenticated non-tool `/mcp/approvals/*` & `/mcp/cart-actions/*` routes, URL-encoded path forwarding, structured error formatting & secret-scrubbing logs | Connect directly to PostgreSQL; duplicate dietary/allergen/budget rules; expose extra tools beyond the 8 required | `8001` | Render Web Service |
| `genie-agent` | SSE streaming `/api/genie/chat/stream` (15 event types), authoritative structured response & natural `speech_text` builder (`response_builder.py`), optional consent-gated server STT proxy (`POST /api/genie/stt/transcribe`, disabled unless `GENIE_STT_API_KEY` set), conversation CRUD (`/api/genie/conversations*`), dedicated `genie` DB schema (`conversations`, `conversation_messages`, `conversation_tool_events`, `pending_order_actions` with Fernet-encrypted confirmation IDs), provider-independent LLM adapter, short-lived RAM-only MCP token bridge, deterministic confirmation gate, `<untrusted_tool_data>` framing | Bypass `/mcp` to call `commerce-api` ordering endpoints or `public` DB tables directly; auto-confirm orders or forge approval flags; send raw `confirmation_id` to LLM/SSE/logs; store raw user audio | `8002` | Render Web Service |
| `web` | Auth UI, profile & allergen settings, MCP PAT manager, restaurant/menu browser, cart, preview & explicit confirmation UI (including independent budget override & >₹2,000 step-up controls), Genie streaming chat, live order tracking | Compute authoritative totals or bypass backend validation; store passwords or raw MCP tokens permanently after creation | `5173` | Vercel Static SPA |

### Exact 8 MCP Tools (`/mcp`)

1. `search_restaurants` — filter by city, cuisine, query, open status, price band, dietary/allergen profile, max ETA/price; returns structured restaurant metadata with `is_open` and estimated travel/ETA context.
2. `get_menu` — returns dishes for a `restaurant_id` (preserving `R001`–`R120`), with dietary/allergen compliance flags and reasons evaluated server-side against the authenticated user's profile.
3. `add_to_cart` — validates restaurant open status, dish existence, dietary rule, allergen rule, and unknown-allergen conservative rule on the backend before mutating the user's cart.
4. `view_cart` — returns the authenticated user's active cart with server-computed subtotal, delivery fee, total, ETA, and any active policy notices (e.g., budget exceeded, >₹2,000 step-up required).
5. `preview_order` — freezes a validated cart snapshot, computes authoritative pricing, checks all safety/policy rules, creates a single-use expiring `confirmation_id` in `order_confirmations`, and returns explicit required confirmations (`requires_budget_override`, `requires_high_value_confirm`).
6. `place_order` — requires a valid, unexpired, unused `confirmation_id` belonging to the caller, verifies the cart snapshot hash matches, re-checks restaurant open status, dietary/allergen safety, and requires server-recorded approval(s) for budget override and/or >₹2,000 before atomically creating the order.
7. `track_order` — returns user-scoped order status, ETA, items snapshot, and `order_status_history` timeline.
8. `cancel_order` — transitions a cancellable user-owned order to `cancelled` and records an entry in `order_status_history`.

## 3. API Communication & Confirmation Flow

```mermaid
sequenceDiagram
    participant U as User (Web)
    participant A as genie-agent
    participant M as mcp-server (/mcp)
    participant C as commerce-api
    participant D as PostgreSQL

    U->>A: "Order 10 paneer biryanis for the office" (JWT)
    A->>M: tools/list & tools/call (Bearer token)
    M->>C: HTTP call with caller Bearer token
    C->>D: Query catalog & user_profiles
    C-->>M: Policy-checked results + structured data
    M-->>A: Typed MCP tool result
    A-->>U: Streamed options / preview card (never auto-places)

    U->>C: Explicit approval click(s) (budget override / >₹2,000 / confirm)
    Note over C,D: Server records approval bound to confirmation_id + user_id + snapshot hash
    U->>A: "Confirm and place order" (with confirmation_id)
    A->>M: tools/call place_order(confirmation_id)
    M->>C: POST /orders (Bearer token)
    C->>D: Atomic transaction (lock confirmation, verify approvals, create order)
    C-->>M: Order created (server total, status=confirmed)
    M-->>A: Typed order confirmation
    A-->>U: Streamed order confirmation + tracking link
```

### Dual Independent Approval Policy (Decision #5)

Both rules are enforced **independently** inside `commerce-api` and recorded server-side on `order_confirmations`:

| Condition | Trigger | Required Server-Side Approval |
| --- | --- | --- |
| Saved default budget exceeded | `user_profile.default_budget IS NOT NULL AND server_total > default_budget` | `budget_override_approved = true` with `budget_override_approved_at` and `budget_override_approved_total` matching `server_total` (only settable via an explicit user-authenticated REST confirmation endpoint — **never** accepted as a free-form boolean from an LLM tool call) |
| High-value order | `server_total > 2000` (₹2,000) | `high_value_approved = true` with `high_value_approved_at` and `high_value_approved_total` matching `server_total` (independent explicit user action) |
| Standard order confirmation | Every order | Valid, unexpired, single-use `confirmation_id` matching `(user_id, cart_snapshot_hash, server_total)` |

If **both** `default_budget` and `₹2,000` are exceeded, **both** independent server-side approvals must exist before `place_order` succeeds.

> **MCP-only clients:** When an external MCP client (Claude Desktop / Cursor) hits a budget-override or high-value gate, `preview_order` / `place_order` returns a structured refusal listing the exact missing approval(s) and an approval link/reference so the user approves explicitly via the authenticated web/API confirmation endpoint before retrying `place_order`. An external LLM cannot bypass either gate by passing `confirm=true` or `override_budget=true`.

## 4. Security Architecture

1. **Password Storage:** Argon2id via `argon2-cffi` (salted, memory-hard, calibrated parameters). Never plaintext, MD5/SHA, or reversible encryption.
2. **Authentication & Token Separation:**
   - Browser sessions use short-lived signed JWT access tokens (`sub=user_id`, `aud=twiggy-commerce-api`, `exp`, `jti`).
   - External MCP clients use revocable, expiring Personal Access Tokens (`tg_mcp_<random>`), stored **only as SHA-256 hashes** in `mcp_tokens` with explicit `scopes`.
   - `genie-agent` validates the user's JWT (or exchanges it via a short-lived MCP-scoped bearer token endpoint on `commerce-api`) so Genie calls `/mcp` with least-privilege, user-scoped credentials.
   - Secret keys and DB credentials come solely from environment variables.
3. **Zero-Trust Policy Engine (`commerce-api`):**
   - **Dietary enforcement:** `veg` permits only `veg_type == 'veg'`; `jain` permits only `veg_type == 'veg' AND jain_friendly == true`; `nonveg` permits `veg`, `egg`, `nonveg`.
   - **Allergen enforcement:** normalizes synonyms (`peanuts` → `peanut`, `tree nuts` → `tree_nut`, etc.) and rejects any dish whose allergen list intersects the user's allergens.
   - **Conservative unknown-allergen policy:** if `dishes.allergens` is `NULL` (missing/unknown) and the user has any allergen restriction configured, the dish is **rejected** with reason `ALLERGEN_DATA_UNKNOWN`.
   - **Closed-restaurant enforcement:** restaurants with `is_open == false` cannot receive cart additions, previews, or orders (re-checked inside the `place_order` transaction).
   - **Cross-user isolation (IDOR prevention):** every query on `user_profiles`, `carts`, `cart_items`, `order_confirmations`, `orders`, `order_items`, `order_status_history`, and `mcp_tokens` filters strictly by authenticated `user_id` (returning `404` for inaccessible resources to avoid leaking existence).
   - **Server-authoritative pricing:** unit prices, subtotals, delivery fee, and totals are always calculated on the server from the `dishes` table.
4. **Prompt-Injection Defense:**
   - The official dataset contains **8 prompt-injection payloads** in restaurant `description` fields (see [DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md)).
   - `commerce-api` returns catalog strings as plain data fields (stripped of control characters; never rendered as HTML).
   - `mcp-server` returns typed JSON structures with explicit untrusted-data field boundaries (`untrusted_description`).
   - `genie-agent` wraps all MCP tool results in `<untrusted_tool_data>` and retrieved preference memory (`CommerceApiPreferenceMemory`, backed by `commerce-api` `/api/preferences` — zero direct SQL from Genie or MCP) in `<untrusted_preference_data>`. See [docs/PREFERENCE_MEMORY.md](docs/PREFERENCE_MEMORY.md).
   - Even if an LLM were compromised by a prompt injection, backend enforcement (open status, allergens, dietary rules, server-side address & pricing, confirmation IDs, budget override approval, and >₹2,000 approval) prevents unauthorized ordering or address hijacking.
5. **Observability:** Structured JSON logs with `request_id` correlation across `web` → `genie-agent` → `mcp-server` → `commerce-api`, redacting `Authorization`, cookies, tokens, and passwords.

## 5. LLM Provider Architecture (`genie-agent`)

- Defined behind a minimal abstract protocol (`LLMProvider`) supporting streaming deltas and native tool-calling.
- **Initial default adapter:** OpenAI-compatible HTTP client driven by:
  - `LLM_PROVIDER=openai_compatible`
  - `LLM_BASE_URL` (e.g., Google Gemini `https://generativelanguage.googleapis.com/v1beta/openai/`, Groq `https://api.groq.com/openai/v1`, OpenAI, or OpenRouter)
  - `LLM_API_KEY` (redacted across logs/SSE including `gsk_*`, `sk-*`, `AIza*`, and `AQ.*`)
  - `LLM_MODEL` (e.g., `gemini-3.5-flash-lite`; `OpenAICompatibleProvider` preserves optional `tool_calls[].extra_content` such as Gemini `thought_signature` across multi-turn tool loops and maps HTTP `404` to `LLM_MODEL_NOT_FOUND`)
- **Extensibility:** Adding native `gemini` or `anthropic` adapters later only requires implementing the same `LLMProvider` interface and registering it in the provider factory—no changes to agent loop, MCP client, or UI streaming protocol.
- **Deterministic test mode:** Automated unit/integration tests inject a scripted fake `LLMProvider` so CI and offline tests never hit paid APIs or fabricate live results.

## 6. Order Lifecycle & Status Simulation

```mermaid
stateDiagram-v2
    [*] --> PLACED: place_order (atomic)
    PLACED --> ACCEPTED: simulator
    ACCEPTED --> PREPARING: simulator
    PREPARING --> OUT_FOR_DELIVERY: simulator
    OUT_FOR_DELIVERY --> DELIVERED: simulator
    PLACED --> CANCELLED: cancel_order
    ACCEPTED --> CANCELLED: cancel_order
    PREPARING --> CANCELLED: cancel_order
    DELIVERED --> [*]
    CANCELLED --> [*]
```

Every transition appends an immutable record to `order_status_history` with `previous_status`, `new_status`, `changed_at`, `actor` (`user`, `system`, `simulator`), and `description`. Cancellation is permitted before `OUT_FOR_DELIVERY` (`PLACED`, `ACCEPTED`, `PREPARING`). The simulator uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` with configurable stage timings via environment variables (`ORDER_SIM_*`).

## 7. Dependencies & Integration Risks

| Risk | Details / Observation from Environment | Mitigation |
| --- | --- | --- |
| **Python 3.14.7 wheel compatibility** | Host machine runs `Python 3.14.7`; some packages (e.g., `argon2-cffi`, `mcp`, `psycopg2-binary`) may lag on 3.14 wheels on Windows. | Standardize Docker containers on `python:3.12-alpine` (digest-pinned, non-root `appuser`, patched via `apk upgrade --no-cache`) while testing local `.venv` installs explicitly before locking versions. |
| **Docker daemon availability** | `docker info` could not reach the Docker Engine pipe inside the restricted session (Docker Desktop may not be started yet). | Confirm Docker Desktop is running when starting Phase 1 Compose bring-up; keep `DATABASE_URL` env-driven so local Postgres 18.6 or Neon works identically. |
| **Neon PostgreSQL compatibility** | Neon requires `sslmode=require`, uses pooled connections (PgBouncer), and disables some server-side features across transaction pooling. | Use `SQLAlchemy 2.0` + `psycopg` (or `psycopg2-binary`) with `pool_pre_ping=True`, standard SQL/JSONB, no session-level temp tables or advisory locks in request paths, and `sslmode` driven by `DATABASE_URL`. |
| **Official MCP SDK Streamable HTTP API evolution** | The official `mcp` Python SDK evolved quickly across `1.x` releases (including `FastMCP`, stateless HTTP, and auth middleware). | Pin the exact tested `mcp` version in `mcp-server/requirements.txt` and write real MCP-client integration tests covering auth rejection, `tools/list`, and all 8 `tools/call` paths. |
| **`passlib` + `bcrypt 5.0` trap** | Host global env has `passlib 1.7.4` + `bcrypt 5.0.0`, which have known breakage. | Decision #3 already solves this: use `argon2-cffi` directly inside isolated `.venv` / Docker images and do not install `passlib`. |
| **Dataset quirks (Intent #5 & #6, duplicate dish names)** | 739 duplicate `(restaurant_id, name)` pairs; 0 `"paneer biryani"` in Pune; `"Spice House 7"` mismatches `R007` (`Dosa Junction 7`); `spice_level` starts at `0`. | Documented in [DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md). Never index `(restaurant_id, name)` as unique; handle empty search results and near-matches honestly in Genie. |
| **Multi-service CORS & SSE buffering** | Streaming SSE across Vercel → Render can buffer if proxy headers aren't set. | Set `Cache-Control: no-cache`, `X-Accel-Buffering: no`, explicit CORS allowlist via `CORS_ORIGINS`, and heartbeat comments during long tool calls. |
| **No pnpm / uv on host** | Host has `npm 11.11.1` and `pip 26.1.2`. | Standardize scripts on `npm` for `web/` and `python -m venv` + `pip` / Docker for Python services. |

## 8. Proposed Repository Directory Structure

```text
Twiggy Genie/
├── .env.example                 # Root env template for Compose & reference
├── .gitignore
├── ARCHITECTURE.md              # This file
├── README.md                    # Project overview & setup guide
├── docker-compose.yml           # Added incrementally (Phase 1: db + commerce-api; Phase 3-5: mcp/agent/web)
├── docs/
│   ├── DATASET_SCHEMA.md        # Verified v1 dataset analysis
│   ├── DATABASE_DESIGN.md       # PostgreSQL schema, ER diagram, constraints
│   └── IMPLEMENTATION_PLAN.md   # Phase-by-phase plan & verification gates
├── data/
│   └── raw/
│       └── twiggy_genie_v1/     # Extracted official dataset (gitignored zip)
├── commerce-api/                # Component 1: Authoritative FastAPI backend (Phase 1)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── README.md
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/0001_initial_schema.py
│   ├── app/
│   │   ├── main.py
│   │   ├── api/                 # deps.py + routes/ (health, restaurants)
│   │   ├── core/                # config, security (Argon2id/SHA-256), logging, middleware, errors
│   │   ├── database/            # DeclarativeBase, engine, session, DB health check
│   │   ├── models/              # user, catalog, cart, order (11 tables)
│   │   ├── schemas/             # Pydantic v2 response envelopes & catalog schemas
│   │   ├── services/            # catalog_service, dataset_importer
│   │   ├── scripts/             # seed_dataset.py (CLI)
│   │   └── utils/               # text sanitization & allergen normalization
│   └── tests/                   # Isolated PostgreSQL & unit test suite
├── mcp-server/                  # Component 2: Official MCP Python SDK server (/mcp)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── README.md
│   ├── app/
│   │   ├── main.py              # Starlette + /health + /ready + Streamable HTTP at /mcp
│   │   ├── server.py            # FastMCP (stateless_http=True, DNS rebinding protection)
│   │   ├── config.py
│   │   ├── auth/                # Bearer middleware + ContextVar + Commerce API token resolver
│   │   ├── services/            # Async CommerceApiClient + canonical error translator
│   │   ├── schemas/             # Strongly typed Pydantic v2 schemas for the 8 tools
│   │   ├── tools/               # Exact 8 MCP tool modules
│   │   └── logging/             # Structured JSON logging with secret redaction
│   └── tests/                   # Unit + live Streamable HTTP MCP client E2E tests
├── genie-agent/                 # Component 3 (backend): Streaming AI agent + MCP client
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── README.md
│   ├── migrations/
│   │   ├── env.py               # Dedicated `genie` schema (`alembic_version_genie`)
│   │   └── versions/g001_genie_initial.py
│   ├── app/
│   │   ├── main.py              # FastAPI app + RequestContextMiddleware + lifespan
│   │   ├── config.py            # GENIE_* / LLM_* env config
│   │   ├── api/                 # deps, health, chat (/stream), conversations CRUD
│   │   ├── agent/               # orchestrator, confirmation_gate, intent_parser, planner, safety, state_machine, prompts
│   │   ├── conversations/       # SQLAlchemy models, Fernet crypto, repo, service (PreferenceMemoryStore ABC)
│   │   ├── llm/                 # LLMProvider ABC + openai_compatible adapter + factory
│   │   ├── mcp/                 # ephemeral token_bridge, official SDK Streamable HTTP client, registry, executor
│   │   ├── observability/       # JSON logging with secret scrubbing + UserRequestLimiter + verified cost estimator
│   │   └── streaming/           # 15 structured SSE event types + formatter
│   └── tests/                   # Unit + live MCP Streamable HTTP E2E + skippable live LLM test
├── web/                         # Component 3 (frontend): React + Vite + TS + shadcn/ui
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── lib/
│   │   └── types/
│   └── vercel.json
└── eval/                        # Phase 6: 40-intent evaluation harness
```
