# Twiggy Genie Web (`web/`)

React + Vite + TypeScript + Tailwind CSS frontend for **Twiggy Genie**. Connects strictly to **Commerce API (`:8000`)** and **Genie Agent API (`:8002`)** — the browser never connects directly to the MCP server or PostgreSQL.

## Local Development

```powershell
cd web
npm install
npm run dev
```

Open `http://localhost:5173`. Ensure `postgres`, `commerce-api`, `mcp-server`, and `genie-agent` are running (`docker compose up -d`).

## Environment Configuration

Public Vite variables only (no secrets):

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_COMMERCE_API_URL` | `http://localhost:8000` | Commerce API base URL |
| `VITE_GENIE_AGENT_URL` | `http://localhost:8002` | Genie Agent SSE streaming API base URL |

## Architecture Notes

- **Session storage:** Short-lived revocable JWT stored strictly in `sessionStorage` via Zustand (`authStore.ts`) — never `localStorage`, never passwords, never raw MCP tokens. (Backend does not issue `HttpOnly` cookies.)
- **SSE streaming:** Uses Fetch `ReadableStream` with `SSEStreamParser` (`src/lib/sse/parser.ts`) so `Authorization: Bearer <JWT>` headers are sent safely and all 15 event types are handled incrementally across partial chunks.
- **Zero direct ordering bypass:** `place_order` is never called directly from React. `OrderPreviewCard` submits explicit user approvals (`approve budget`, `approve high-value`, `confirm`, `cancel`) through the Genie Agent conversation stream.
- **Cart & Guardrails:** Live cart mutations use authenticated Commerce API endpoints (`/api/cart/*`). Backend dietary, allergen, unknown-metadata, closed-restaurant, and single-restaurant cart errors are surfaced verbatim.

## Scripts

```powershell
npm run typecheck   # TypeScript strict check
npm run test        # Vitest + React Testing Library unit/component tests
npm run build       # Production build (dist/)
npm run test:e2e    # Playwright browser E2E suite (against live stack)
```
