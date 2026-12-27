# Twiggy Genie — Cursor MCP Client Interoperability Report

- **Date:** `2026-12-27`
- **MCP Server Commit:** `b741fec` (`Twiggy MCP Server` v`0.3.0`, protocol `2025-11-25`)
- **Endpoint & Transport:** `http://localhost:8001/mcp` (dev) / `http://127.0.0.1:8201/mcp` (isolated QA) — **Streamable HTTP**
- **Cursor Installed on Host:** **NO** (`Cursor.exe` not found at `%LOCALAPPDATA%\Programs\cursor\Cursor.exe` or `C:\Program Files\cursor`; `cursor` CLI not in `PATH`; only a residual `%USERPROFILE%\.cursor` directory exists)
- **Overall Cursor Verification Status:** **`BLOCKED` (client application not installed on this machine)**

> **Honesty note:** This is a **client-availability blocker**, NOT an MCP server failure. The server passed all protocol, schema, auth, multi-user isolation, confirmation-safety, `@modelcontextprotocol/inspector@2.21.0 --cli` (`12/12`), and interactive Inspector Web UI checks (`PASS`). Interactive Cursor desktop execution must be run on a workstation with Cursor installed.

## 1. Validated Cursor Configuration Format (Not Committed With Secrets)

Per Cursor's documented `mcp.json` format (`.cursor/mcp.json` or `~/.cursor/mcp.json`), `${env:VAR}` header interpolation is supported:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8001/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TWIGGY_QA_MCP_TOKEN}"
      }
    }
  }
}
```

*(For the isolated QA stack, change `url` to `http://127.0.0.1:8201/mcp`.)*

### Practical Setup Warning (GUI Environment Inheritance)
- GUI-launched desktop apps on Windows/macOS/Linux may not inherit shell-only variables unless set in Windows User Environment Variables or launched from the terminal where `TWIGGY_QA_MCP_TOKEN` is exported.
- Never hardcode a real `tg_mcp_*` token in any tracked `.cursor/mcp.json` file.

## 2. Cursor Acceptance Checklist (Pending Workstation With Cursor Installed)

| # | Acceptance Check | Status | Notes |
| --- | --- | --- | --- |
| 1 | Cursor detects `twiggy-genie` MCP server | **BLOCKED** | Cursor not installed on host |
| 2 | Connects over Streamable HTTP w/ `${env:TWIGGY_QA_MCP_TOKEN}` | **BLOCKED** | Verify env-var interpolation in target Cursor build |
| 3 | Discovers all 8 tools (`search_restaurants` .. `cancel_order`) | **BLOCKED** | Already verified via Inspector v2.21.0 (`8/8`) |
| 4 | Tool descriptions & input schemas visible | **BLOCKED** | Already verified via Inspector v2.21.0 (`8/8`) |
| 5 | `search_restaurants` executes | **BLOCKED** | Already verified via Inspector v2.21.0 |
| 6 | `get_menu` executes | **BLOCKED** | Already verified via Inspector v2.21.0 CLI |
| 7 | `view_cart` returns scoped QA cart | **BLOCKED** | Already verified via Inspector v2.21.0 CLI |
| 8 | `preview_order` returns valid preview | **BLOCKED** | Already verified via Inspector v2.21.0 CLI |
| 9 | `place_order` blocks missing/invalid confirmation | **BLOCKED** | Already verified via Inspector v2.21.0 CLI & suite |
| 10 | Cross-user requests rejected | **BLOCKED** | Already verified via `multi_user_isolation_results.json` |
