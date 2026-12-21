# Genie AI Agent (`genie-agent`)

Streaming conversational AI food-ordering agent connected strictly to **Twiggy MCP Server (`/mcp`)** through the **official MCP Python SDK client**.

## Key Architecture Highlights

- **Dedicated PostgreSQL schema:** `genie` (`conversations`, `conversation_messages`, `conversation_tool_events`, `pending_order_actions`) managed by its own Alembic version table (`genie.alembic_version_genie`). Zero direct reads/writes to Commerce API tables.
- **Short-lived MCP Token Bridge:** Validates user JWT via `GET /api/auth/me`, mints a 10-minute MCP token (`POST /api/auth/mcp-tokens` with `expires_in_minutes`), keeps it strictly in RAM for the streaming turn, and revokes it in `finally:`.
- **Encrypted Confirmation Storage:** Pending `confirmation_id` values are encrypted at rest with **Fernet** (`GENIE_ENCRYPTION_KEY`) and replaced with non-secret `confirmation_reference` (`ref_*`) tokens before entering LLM context, SSE events, or logs.
- **Deterministic Confirmation Gate:** LLM calls to `place_order` are **always blocked**. Independent budget-override and `> ₹2,000` approvals execute only via authenticated non-tool MCP endpoints (`/mcp/approvals/*`) after explicit user approval replies; final `place_order` executes only after a clear affirmative reply in `AWAITING_ORDER_CONFIRMATION`.
- **Provider-Independent LLM Adapter:** Defaults to `openai_compatible` (OpenAI, OpenRouter, or any OpenAI-compatible endpoint) with native streaming tool-calling. Native Gemini/Anthropic adapters plug into `app/llm/providers/` and `app/llm/factory.py`.
- **Prompt-Injection Defense:** All MCP tool results are scrubbed and wrapped in `<untrusted_tool_data>` delimiters before entering LLM context.

## Endpoints (Port `8002`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Liveness & LLM configuration status |
| `GET` | `/health/ready` | Public | Readiness probing Genie DB, Commerce API, MCP server, and Fernet key |
| `POST` | `/api/genie/chat/stream` | Bearer JWT | SSE streaming chat with real MCP tool calls & trace |
| `GET` | `/api/genie/conversations` | Bearer JWT | List authenticated user's conversations |
| `GET` | `/api/genie/conversations/{id}` | Bearer JWT | Get messages, sanitized tool events, and safe pending preview summary |
| `PATCH` | `/api/genie/conversations/{id}` | Bearer JWT | Rename conversation |
| `DELETE` | `/api/genie/conversations/{id}` | Bearer JWT | Soft-delete conversation and invalidate pending actions |

## Local Startup (Docker Compose)

```powershell
# Ensure GENIE_ENCRYPTION_KEY is set to a valid Fernet key in .env:
# python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
docker compose up -d --build postgres commerce-api mcp-server genie-agent
docker compose exec genie-agent python -m alembic upgrade head
curl http://localhost:8002/health
curl http://localhost:8002/health/ready
```

## SSE Event Types

`conversation.created`, `message.started`, `message.delta`, `agent.status`, `tool.started`, `tool.completed`, `tool.failed`, `clarification.required`, `order.preview`, `approval.required`, `order.confirmation.required`, `order.placed`, `order.cancelled`, `error`, `message.completed`.

## Configuring a Live LLM Provider

Set in `.env` (never commit `.env`):
```env
GENIE_LLM_PROVIDER=openai_compatible
GENIE_LLM_BASE_URL=https://api.openai.com/v1
GENIE_LLM_API_KEY=<your-key>
GENIE_LLM_MODEL=gpt-4o-mini
```
Restart `genie-agent` with `docker compose up -d genie-agent`. Without a live key, deterministic unit and mocked-LLM + real-MCP E2E tests pass while `tests/test_llm_live.py` skips honestly.
