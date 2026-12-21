# Twiggy Genie

AI-powered food ordering platform built with **three independently runnable backend services** (`commerce-api`, `mcp-server`, `genie-agent`), a standalone **React + Vite** web application (`web`), and **PostgreSQL 18.6** (Docker locally, Neon-compatible in production).

> **Project Status:** **`commerce-api` and `mcp-server` are implemented and verified** (PostgreSQL `18.6`, Alembic `0002_phase2_auth_and_lifecycle (head)`, `commerce-api` `32/32` pytest passing, `mcp-server` official MCP SDK `1.30.0` Streamable HTTP at `/mcp` exposing exactly 8 tools with `7/7` unit + live E2E MCP client tests passing against isolated `twiggy_genie_test`). `genie-agent` and `web` have not been started yet.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Service boundaries, security model, dual approval policy, LLM adapter, integration risks, and directory structure
- [commerce-api/README.md](commerce-api/README.md) — Backend setup, endpoints, seeding options, and Neon compatibility
- [mcp-server/README.md](mcp-server/README.md) — Remote Streamable HTTP MCP server (`/mcp`), 8 tools, and external client configs
- [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) — MCP authentication flow, approval security, error codes, and tool examples
- [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md) — Verified analysis of `twiggy_genie_v1.zip` (120 restaurants, 3,000 dishes, 40 intents, 8 embedded prompt injections, 9 closed restaurants)
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — PostgreSQL schema (10 core tables + `mcp_tokens`), constraints, indexes, and ER diagram
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — Phase-by-phase build and verification plan (Phases 1–6)
- [.env.example](.env.example) — Environment variable template for local Compose and production deployments

## Quick Start (Phase 1: Docker PostgreSQL 18.6 + Commerce API)

```powershell
# 1. Configure environment variables (never commit .env)
Copy-Item .env.example .env

# 2. Start PostgreSQL 18.6 (ensure Docker Desktop is running)
docker compose up -d postgres

# 3. Run Alembic migrations
Set-Location commerce-api
.\.venv\Scripts\python.exe -m alembic upgrade head

# 4. Seed the official dataset (idempotent; auto-prefers JSON and skips duplicate CSV)
.\.venv\Scripts\python.exe -m app.scripts.seed_dataset

# 5. Start the FastAPI server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 6. Run automated tests (isolated *_test PostgreSQL database)
.\.venv\Scripts\python.exe -m pytest
```

## Implemented Endpoints (`commerce-api`)

See [commerce-api/README.md](commerce-api/README.md) for full schemas, fee policy, error codes, and curl examples.

- **Health:** `GET /health`, `GET /api/health/database`
- **Auth & Tokens:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `POST/GET /api/auth/mcp-tokens`, `DELETE /api/auth/mcp-tokens/{token_id}`, internal `POST /internal/auth/resolve-mcp-token` (hidden from OpenAPI, requires `X-Internal-Service-Secret`)
- **Evaluation Token:** `POST /api/eval/token` (exact `{"token": "..."}` response, fresh isolated user per call)
- **Profile:** `GET /api/profile`, `PATCH /api/profile`
- **Catalog & ETA Search:** `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu`
- **Cart:** `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
- **Checkout & Dual Approvals:** `POST /api/checkout/preview`, `POST /api/checkout/confirmations/{confirmation_id}/approve-budget-override`, `POST /api/checkout/confirmations/{confirmation_id}/approve-high-value`, `POST /api/checkout/place-order`
- **Orders:** `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel` (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` simulator; cancellable before `OUT_FOR_DELIVERY`)

## Locked Phase 0 Decisions

- **Database:** Docker **PostgreSQL 18.6** for local development via Docker Compose; **Neon PostgreSQL** compatible for production.
- **LLM Provider:** Provider-independent adapter interface via environment variables, defaulting to an **OpenAI-compatible** adapter (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`), extensible to native Gemini and Anthropic adapters.
- **Password Hashing:** **Argon2id** via `argon2-cffi`.
- **Service Topology:** Independent `commerce-api`, `mcp-server`, `genie-agent`, and `web`. Genie consumes the exact same 8 MCP tools at `/mcp` as external MCP clients via an official MCP Python client.
- **Budget & High-Value Approvals:** Saved `default_budget` is always enforced unless a server-recorded explicit user approval exists for that exact preview/total. Orders exceeding **₹2,000** independently require a separate server-recorded explicit user confirmation. When both apply, **both** approvals are required.

## Host Environment Requirements (Inspected)

| Tool | Detected | Notes |
| --- | --- | --- |
| Docker | `29.9.3` | Needed for Docker Compose PostgreSQL 18.6 (ensure Docker Desktop is running before Phase 1) |
| Node.js / npm | `v20.20.0` / `11.11.1` | Used for `web/` (`pnpm` not installed) |
| Python | `3.14.7` | Docker services will pin `python:3.12-slim` to avoid 3.14 wheel gaps; local `.venv` also supported |
| Git | `2.55.0.windows.5` | Ready to initialize repository |
| Local PostgreSQL | `18.6` binaries present | Optional fallback; primary local DB is Docker PostgreSQL 18.6 |

## Dataset Placement

Raw dataset files are **excluded from version control** (`.gitignore` ignores `data/raw/`). Before running `seed_dataset`, download the official `twiggy_genie_v1.zip` dataset archive and extract it so the following files exist locally:

```text
data/raw/twiggy_genie_v1/
├── README.md
├── restaurants.json
├── restaurants.csv
├── dishes.json
├── dishes.csv
└── intents.json
```

Then run `python -m app.scripts.seed_dataset` from `commerce-api/` (or inside the `commerce-api` container via Docker Compose).
