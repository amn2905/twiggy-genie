# Twiggy Genie — G4.2 Voice, External Clients & Independent Pentest Scope

## 1. Automated vs Physical Voice Testing Matrix

| Check | Coverage | Status | Notes |
| --- | --- | --- | --- |
| Speech adapter lifecycle, segment dedup, error handling | `web/src/lib/voice/voice.test.ts` (`9/9`) | **PASS (automated)** | Unit tests cover interim/final segments, duplicate prevention, and cleanup |
| Multilingual language detection (`en`, `hi`, `hinglish`, `auto`) | `genie-agent/tests/test_nlu_voice_multilingual.py` | **PASS (automated)** | Verified script/marker detection and context tracking |
| Semantic confirmation gate & low-confidence voice fail-closed (`< 0.70`) | `test_nlu_voice_multilingual.py` | **PASS (automated)** | Low/null STT confidence fails closed to `AMBIGUOUS` |
| Optional server STT consent, disabled-by-default, MIME check | `test_response_builder_and_stt.py` | **PASS (automated)** | Disabled unless `GENIE_STT_API_KEY` set; raw audio never stored |
| Live microphone capture (English & Hinglish) | Physical desktop Chrome/Edge, Android Chrome, iOS Safari | **BLOCKED** | Physical audio hardware & human speech input unavailable in automated session |
| Browser microphone permission denial & unavailable mic UX | Physical/interactive browser permission prompt | **BLOCKED** | Requires human verification across target OS/browsers |
| Live TTS spoken output, `en-IN`/`hi-IN` voices, interruption & autoplay | Physical speaker/audio hardware | **BLOCKED** | Requires human listening verification |

## 2. External Client Interoperability

| Client / Tool | Status | Evidence / Blocker |
| --- | --- | --- |
| Raw HTTP JSON-RPC + Official Python MCP SDK (`2025-11-25`) | **PASS** | `verify_external_mcp.py`, `mcp-server/tests/test_mcp_e2e.py` (`8/8` tools & schemas) |
| MCP Inspector (`@modelcontextprotocol/inspector@2.21.0` Web UI & CLI) | **PASS** | Prior M3 acceptance evidence in `qa/results/external_mcp_acceptance/` |
| Cursor Desktop IDE MCP integration | **BLOCKED** | `Cursor.exe` is not installed on this workstation; re-verify on a host with Cursor installed using `.cursor/mcp.json` from `docs/MCP_INTEGRATION.md` |
| Independent third-party penetration test | **NOT EXECUTED** | Out of automated scope; requires authorized external tester against a staging environment |

## 3. Independent Penetration-Testing Scope (Staging Only)

> **Authorization rule:** Execute **only** against an isolated staging environment with written authorization — never against unapproved public/third-party infrastructure.

### In-Scope Targets
1. `web` SPA edge (port `8080`, Nginx headers, CSP, reverse proxy `/api/` & `/api/genie/`).
2. `commerce-api` REST + SSE endpoints (auth, profile, preferences, catalog, cart, checkout, orders, groups, suggestions).
3. `mcp-server` remote Streamable HTTP endpoint (`/mcp`) and authenticated non-tool routes (`/mcp/approvals/*`, `/mcp/cart-actions/*`).
4. `genie-agent` API (`/api/genie/chat/stream`, `/conversations*`, `/suggestions`, `/stt/transcribe` if enabled).

### Required Test Categories
- **Authentication & Session Management:** JWT tampering, alg confusion (`none`), expired/revoked `jti` reuse, `HttpOnly` cookie flags (`Secure`, `SameSite`), CSRF double-submit bypass, Argon2id/login brute-force rate limiting, MCP token hashing & revocation.
- **Authorization & IDOR:** Cross-user reads/writes across carts, order previews/confirmations, orders, order SSE streams, preferences, conversations, group rooms, and guest `X-Group-Member-Token` scopes.
- **Order Confirmation & Financial Integrity:** Missing/invalid/expired/replayed `confirmation_id`, concurrent `place_order` race conditions, cart fingerprint tampering after preview, independent budget-override vs `> ₹2,000` approval bypass attempts, negative/zero quantities, stale/client-supplied prices.
- **Prompt Injection & MCP Tool Security:** Malicious instructions embedded in restaurant descriptions, dish names, and historical `user_preferences`; attempts to forge `user_id` or approval booleans via MCP args; attempts to invoke `place_order` without explicit confirmation; DNS rebinding (`Host` header spoofing) on `/mcp`.
- **Injection & Web Vulnerabilities:** SQL injection across search/filter/cursor (`Last-Event-ID`), stored/reflected XSS in chat Markdown/restaurant names/addresses, path traversal, mass assignment, unsafe deserialization, error-message secret leakage.
- **SSRF & External Fetch Abuse:** `OPEN_METEO_BASE_URL`, `GENIE_LLM_BASE_URL`, `COMMERCE_API_BASE_URL`, and `MCP_SERVER_URL` abuse vectors; verify user-supplied input cannot redirect server-side HTTP clients.
- **SSE & DoS Resilience:** Query-parameter JWT rejection, per-user distributed Redis SSE lease bypass attempts across multiple replicas, slow-consumer memory exhaustion, malformed `Last-Event-ID` handling, request-body size limits (`413`), and Redis/rate-limiter behavior under burst traffic.
- **Group Order Invite Security:** Invite hash fragment handling (`#invite=...`), expiry/revocation, usage limits, cross-member diet/allergen enforcement.

### Out of Scope
- Third-party SaaS infrastructure (Google Gemini, Groq, Open-Meteo, hosting provider control planes).
- Destructive denial-of-service against shared/production systems or physical social engineering.

### Expected Deliverable from Tester
- Executive summary, CVSS-scored findings, reproducible PoCs (sanitized), remediation verification, and sign-off statement prior to public production release.
