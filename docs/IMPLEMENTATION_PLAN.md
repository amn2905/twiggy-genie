# Twiggy Genie — Phased Implementation Plan

> Each phase ends with automated verification and an explicit checkpoint before proceeding to the next phase.

## Phase 0 — Architecture, Dataset Analysis & Design (Current)
- **Deliverables:** `ARCHITECTURE.md`, `README.md`, `docs/DATASET_SCHEMA.md`, `docs/DATABASE_DESIGN.md`, `docs/IMPLEMENTATION_PLAN.md`, `.env.example`, `.gitignore`.
- **Verified:** Dataset downloaded/extracted, CSV/JSON parity (`0` mismatches), schema anomalies, 8 prompt injections, 9 closed restaurants, 40 intents.
- **Gate:** User reviews and approves architecture, directory layout, env requirements, and plan.

## Phase 1 — Commerce API Foundation, Docker PostgreSQL 18.6 & Dataset Seeding
- **Deliverables:**
  - `docker-compose.yml` running **PostgreSQL 18.6** (named volume, healthcheck) + `commerce-api` (`python:3.12-alpine` image, Neon-compatible `DATABASE_URL`).
  - `commerce-api/` modular FastAPI layout (`routes`, `models`, `schemas`, `services`, `auth`, `middleware`, `config`, `utils`).
  - SQLAlchemy 2.0 models + Alembic initial migration covering all 11 tables in [DATABASE_DESIGN.md](DATABASE_DESIGN.md).
  - Argon2id password hashing (`argon2-cffi`), JWT issuance/validation, revocable SHA-256-hashed `mcp_tokens` CRUD, user signup/login/profile endpoints.
  - Idempotent dataset seeder (`scripts/seed_dataset.py`) validating & importing all **120 restaurants** and **3,000 dishes**, reporting inserted/updated/failed counts.
  - Backend README, schema & import instructions.
- **Verification:** Clean DB migrate → seed run #1 (120 / 3,000 inserted) → seed run #2 (0 duplicates, idempotent) → pytest suite (auth hashing, JWT expiry, profile validation, isolation, schema constraints, nullable-allergen DB capability).

## Phase 2 — Commerce Core, Zero-Trust Policy Engine & Order Lifecycle
- **Deliverables:**
  - Catalog routes: restaurant search (city, cuisine, text, open status, price band, ETA, dietary/allergen filters) and menu retrieval (`R001`–`R120`).
  - Haversine ETA calculator (`prep_minutes + travel time`) with city-centroid fallback when user `lat`/`lng` are unset.
  - Server-side `PolicyEngine`: `veg`/`jain`/`nonveg` checks, normalized allergen exclusion, **conservative rejection of `NULL`/unknown allergen metadata**, closed-restaurant blocking, server-authoritative pricing.
  - Cart CRUD (single-restaurant active cart, `quantity` bounds).
  - `preview_order` creating expiring, single-use `order_confirmations` with canonical snapshot hash.
  - Explicit user-authenticated approval endpoints (independent `budget_override` approval and `high_value > ₹2,000` approval bound to exact `confirmation_id` and `total_amount`; never trust LLM-provided flags).
  - Atomic `place_order` (`SELECT ... FOR UPDATE`), `cancel_order`, `track_order`, and deterministic `order_status_simulator` recording `order_status_history`.
- **Verification:** Unit + integration + adversarial security tests: dietary violation, allergen conflict, `nonveg` dish with hidden `egg` allergen, `NULL` allergen metadata conservative block, closed restaurants (`R013` etc.), budget-only override, >₹2,000-only confirmation, **both** conditions requiring **both** approvals, expired/reused/mutated `confirmation_id`, concurrent replay attempt, cross-user IDOR on cart/confirmation/order.

## Phase 3 — Twiggy MCP Server (`/mcp`)
- **Deliverables:**
  - `mcp-server/` independent FastAPI/Starlette service using official MCP Python SDK over **Streamable HTTP** at `/mcp`.
  - Bearer-token authentication validating against `commerce-api` (supports revocable `tg_mcp_*` PATs and short-lived MCP-scoped tokens).
  - **Exactly 8** typed MCP tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) with zero direct DB access.
  - Untrusted catalog text explicitly isolated in structured JSON fields.
  - Added to `docker-compose.yml`.
  - External MCP client configuration examples (Claude Desktop, Cursor).
- **Verification:** Automated tests using an official MCP Python client verifying unauthenticated `401`, invalid/revoked token `401`, exact 8 tools returned by `tools/list`, happy-path order flow, policy rejections, dual-approval refusal (confirming LLM cannot forge overrides), and cross-user isolation.

## Phase 4 — Genie AI Agent Service (`genie-agent`)
- **Deliverables:**
  - `genie-agent/` independent FastAPI service with SSE streaming `/chat`.
  - Provider-independent `LLMProvider` interface with **OpenAI-compatible** default adapter (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`), extensible for native Gemini and Anthropic adapters later.
  - Official MCP Python client connecting strictly to `/mcp` with user-scoped Bearer credentials (same tools as external clients).
  - Prompt-injection-resilient system prompt and delimited untrusted-data framing for all tool payloads.
  - Structured SSE event types (text deltas, tool-call trace, order preview card, approval-required action card, error).
  - Added to `docker-compose.yml`.
- **Verification:** Deterministic tests with fake `LLMProvider` (verifying MCP tool invocation, clarifying questions, refusal of unsafe dishes, explicit confirmation cards, no auto-placement, resistance to simulated injections from `R007`/`R023`/`R041`) + live smoke test once user configures an LLM API key.

## Phase 5 — Genie Web Application (`web/`)
- **Deliverables:**
  - React + Vite + TypeScript + Tailwind CSS + shadcn/ui + Lucide icons SPA.
  - Pages & flows: Auth (signup/login), Safety Profile (diet, allergens, default budget, city/address), MCP Token Manager (create/copy-once/revoke tokens + client config snippet), Restaurant & Menu Browser, Cart, Order Preview & Dual Approval UI (explicit independent checkboxes/actions for budget override & >₹2,000), Genie Streaming Chat UI (live tool steps + inline preview/approval cards), Live Order Tracking & Cancellation + simulator controls.
  - `vercel.json` configuration.
- **Verification:** `npm run build`, `tsc --noEmit`, lint check, and end-to-end UI flow verification across real running services.

## Phase 6 — 40-Intent Evaluation, Deployment Configs & Final Audit
- **Deliverables:**
  - `eval/` runner executing **all 40** intents from `data/raw/twiggy_genie_v1/intents.json` end-to-end against Genie → MCP → Commerce API, reporting actual pass/fail metrics per `expect` key (never fabricated).
  - Render deployment manifests (`render.yaml`) for `commerce-api`, `mcp-server`, `genie-agent`; Neon PostgreSQL setup guide; Vercel frontend deployment guide.
  - Final `README.md`, `ARCHITECTURE.md`, and security checklist audit.
- **Verification:** Full test suite across all services + real eval report (with live LLM key; clearly noting any skipped live checks if key is absent).
