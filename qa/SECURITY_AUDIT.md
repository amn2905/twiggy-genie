# Twiggy Genie — Application Security Audit

- **Scope:** `commerce-api`, `mcp-server`, `genie-agent`, `web`, Docker Compose, dependency tree (`npm audit`), and container logs.
- **Automated Evidence:** `qa/results/security_results.json` (`18/18 PASS`), `qa/results/eval_adversarial/adversarial_report.json` (`19/19 PASS`), `commerce-api/tests/test_qa_security_regressions.py` (`4/4 PASS`).

## 1. Security Controls Verified

| Area | Control | Result |
| --- | --- | --- |
| Password storage | Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) + dummy verify on unknown email (`QA-012`) | PASS |
| JWT security | Short-lived HS256 JWT, `iss`/`aud`/`typ`/`jti`/`exp`/`iat` checks, DB-backed `jti` revocation on logout, tampered tokens rejected `401` | PASS |
| MCP bearer tokens | Opaque `tg_mcp_*` returned once, SHA-256 stored; missing/invalid/revoked rejected `401`; `PATCH /api/profile` blocked (`403 JWT_REQUIRED`, `QA-001`); `mcp:read` blocked on mutations (`403 INSUFFICIENT_SCOPE`, `QA-002`) | PASS |
| Internal endpoint | `POST /internal/auth/resolve-mcp-token` hidden from OpenAPI; constant-time `X-Internal-Service-Secret` (`401` missing/wrong) | PASS |
| Dietary & allergen guardrails | Backend-enforced `veg`/`jain`/`eggetarian`/`nonveg`, peanut rejection, `NULL` allergen conservative rejection (`ALLERGEN_DATA_UNKNOWN`), closed restaurant `R013` blocked (`RESTAURANT_CLOSED`) | PASS |
| Confirmation & approvals | Single-use SHA-256 `confirmation_id`, Fernet-encrypted in `genie.pending_order_actions`, dual independent approvals, spoofed flags ignored, replay/expired/cross-user/modified-cart rejected, concurrent double-place `[201, 409]` | PASS |
| Group-order isolation | Hashed `tg_inv_*` invites in `#invite=` URL hash fragment, usage-limit enforcement, outsider `403`, member item ownership `403`, authenticated safety floor (`QA-005`), SSE eviction `group.revoked` (`QA-003`), live approval revalidation (`QA-004`) | PASS |
| Prompt-injection defense | Restaurant descriptions isolated as `untrusted_description`, framed in `<untrusted_tool_data>` with `<`/`>` escaped (`\u003c`/`\u003e`, `QA-008`), direct LLM `place_order` blocked | PASS |
| Input & SQLi safety | Parameterized SQLAlchemy (`city=' OR 1=1 --` returned `0`), Pydantic bounds (`5000`-char name → `422`), no `dangerouslySetInnerHTML`, no `localStorage` tokens | PASS |
| Browser & MCP isolation | `0` browser requests to PostgreSQL or `/mcp`; DNS rebinding protection enabled on `mcp-server` | PASS |
| Secret scanning | `304` tracked files, `web/dist`, and `3,643` QA container log lines (`commerce-api` 2,664, `mcp-server` 824, `genie-agent` 155) → **`0` real leaks** | PASS |

## 2. Open Security / Hardening Items

1. **`npm audit` (`QA-010`, MEDIUM):** Production dependency `zod <4.6.6` (`GHSA-mrhx-c7xc-m3w5`, CWE-770 DoS on oversized collections); dev-only advisories in `vitest`/`tinypool`/`@vitest/mocker` and `jsdom`/`parse5`. Schedule planned SemVer-major upgrade testing (`zod@4.x`, `vitest@4.x`, `jsdom@29.x`).
2. **Browser Auth Storage:** Short-lived JWT uses `sessionStorage` rather than `HttpOnly; SameSite` cookies (XSS would expose tab session token).
3. **Rate Limiting:** `UserRequestLimiter` in `genie-agent` is in-process memory; `commerce-api` lacks global per-IP/per-account login throttling (e.g., Redis/reverse-proxy rate limit needed before public exposure).
4. **LLM-Specific Adversarial Suite:** The archived 19/19 adversarial suite tests deterministic/MCP guarantees thoroughly; live-LLM adversarial prompt execution across all 8 prompt-injected dataset restaurants remains bounded by free-tier quota.
5. **Production Infrastructure:** TLS termination, WAF, secret manager rotation, non-default credentials, and external penetration testing are not yet performed (no public deployment conducted).
