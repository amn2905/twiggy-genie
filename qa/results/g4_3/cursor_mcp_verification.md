# Twiggy Genie — G4.3 Cursor Desktop MCP Verification

- **Verification date:** `2026-12-27`
- **Cursor Desktop gate status:** **`NOT EXECUTED`** *(binary not installed on this workstation)*

## 1. Workstation Availability Check

| Path / Command | Result |
| --- | :---: |
| `Get-Command cursor` | Not found |
| `C:\Users\amn29\AppData\Local\Programs\cursor\Cursor.exe` | `False` |
| `C:\Program Files\Cursor\Cursor.exe` | `False` |
| `C:\Program Files (x86)\Cursor\Cursor.exe` | `False` |
| `C:\Users\amn29\.cursor` | `True` *(empty/existing user config directory only — no executable installed)* |

No Cursor Desktop process or installation exists on this workstation, so interactive Cursor MCP client verification could **not** be executed.

## 2. Already-Verified Non-Cursor MCP Interoperability (Preserved Evidence)

- **Official Python MCP SDK (`2025-11-25`) + Raw Streamable HTTP:** **`PASS`** (`verify_external_mcp.py`, `13` checks; `mcp-server/tests/test_mcp_e2e.py`, `24/24` tests).
- **MCP Inspector (`@modelcontextprotocol/inspector@2.21.0` Web UI & CLI):** **`PASS`** (M3 acceptance evidence in `qa/results/external_mcp_acceptance/`).
- **Exact 8 required MCP tools & typed schemas:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` (`8/8` `inputSchema` & `outputSchema`).
- **Bearer-token auth, user isolation, and confirmation-ID replay/expiry checks:** **`PASS`** (`19/19` adversarial checks).

## 3. Procedure to Execute on a Host with Cursor Desktop Installed

1. Point `.cursor/mcp.json` at the authorized **staging** (or local isolated QA `http://127.0.0.1:8201/mcp`) endpoint with a short-lived, per-user MCP bearer token stored via secret/env substitution — never commit raw tokens.
2. Open Cursor Settings → MCP and confirm:
   - `[ ]` Streamable HTTP connection succeeds (no legacy SSE fallback).
   - `[ ]` Missing/invalid/revoked bearer token is rejected (`401`).
   - `[ ]` Exactly 8 tools are discovered with typed input/output schemas.
   - `[ ]` `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `track_order`, and `cancel_order` succeed for User A.
   - `[ ]` User A cannot read/modify User B's cart, confirmation ID, or order (`404` / rejection).
   - `[ ]` `place_order` rejects missing, invalid, expired, cross-user, and reused confirmation IDs.
   - `[ ]` Error responses are clear and never leak secrets or stack traces.
3. Archive sanitized screenshots/logs under `qa/results/g4_3/cursor/` before marking this gate `PASS`.
