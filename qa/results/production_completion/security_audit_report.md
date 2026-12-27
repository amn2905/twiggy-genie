# Final Application Security Audit Report

- **Audit date:** `2026-12-27`
- **Base commit:** `d9db22f` (+ uncommitted closure fixes)
- **Scope:** Auth, AuthZ, API, MCP, AI/Agent, Frontend, Edge headers, secrets, and concurrency/SSE safety.
- **Status:** **PASS** *(automated & code-level; third-party staging penetration test remains `NOT EXECUTED`).*

## 1. Control Verification Summary

| Domain | Controls Verified | Evidence | Result |
| --- | --- | --- | :---: |
| **Auth & Sessions** | Argon2id (`argon2-cffi`), PyJWT `jti` revocation, `HttpOnly; SameSite` cookie + `X-CSRF-Token` double-submit, JWT excluded from `sessionStorage`/`localStorage` (confirmed in `auth.test.tsx`), login Redis RL (`15×401, 5×429`) | `commerce-api` `84/84` pytest, live RL probe, Playwright `16/16` | **PASS** |
| **Authorization & IDOR** | Cross-user isolation across carts, confirmations, orders, SSE (`404`, no query JWT), preferences (`404`), conversations, group orders (`X-Group-Member-Token`) | G2 `12/12`, G3 `12/12`, `test_mcp_e2e.py` `5/5`, `adversarial` `19/19` | **PASS** |
| **API & Input Security** | Parameterized SQLAlchemy, body limit (`413`), Pydantic validation, DNS rebinding protection on `/mcp`, CORS allowlist, unified log scrubbing across all 3 backends, `validate_production_safety()` fail-closed | `test_production_validator.py` (`26/26` API, `15/15` MCP, `16/16` Genie), `test_qa_security_regressions.py` (`5/5`) | **PASS** |
| **MCP Security** | Exact 8 tools in `mcp-server/app/tools/`; `MCP_DB_REFS=0`; Bearer resolution via `/internal/auth/resolve-mcp-token`; approvals off-tool | `test_mcp_unit.py`, `test_mcp_e2e.py` `5/5` (`3.11s`) | **PASS** |
| **AI & Agent Safety** | Prompt-injection framing, `NULL`/unknown allergen conservative block, diet enforcement, dual independent budget/`> ₹2,000` approvals, replay/concurrency (`201`+`409`) | `adversarial` **`19/19`**, G2 **`12/12`** | **PASS** |
| **Frontend Security** | `0` secret/DB refs in production `web/src/` (all `6` grep matches are negative assertions in `security.test.ts`), `0` `localStorage` sessions, `0` unexpected console/page errors | Vitest `30/30`, Playwright `16/16` | **PASS** |
| **SSE & Concurrency Security** | Distributed Redis ZSET leases (`cap=10 → 429 → 200`), shielded cancellation cleanup (`anyio.CancelScope(shield=True)`), thread-offloaded Redis rate limits (never disabled) | `test_performance_guards.py` `4/4`, G3 **`12/12`**, `perf_results.json` | **PASS** |
| **Diff Secret Scan** | `DIFF_SECRET_HITS=0` across working tree `git diff` | PowerShell regex scan (`AIza`, `gsk_`, `sk-`, `twg_`, `eyJhbGciOi`) | **PASS** |

## 2. Closure Security/Reliability Fixes
- Thread-safe Redis pool initialization (`threading.Lock`, `max_connections`, `health_check_interval=30`) in `commerce-api`, `mcp-server`, and `genie-agent`.
- Moved `UserRequestLimiter._redis_allow()` outside `self._lock` in `genie-agent` to prevent cross-user lock starvation.
- Closed `orders.py` SSE lease-leak regression introduced by unshielded `anyio.to_thread.run_sync` in `finally:` via `anyio.CancelScope(shield=True)` (caught immediately by `G3-10` and re-verified `12/12`).

## 3. Remaining Non-Code Security Gates
- **Third-party staging penetration test:** **`NOT EXECUTED`** (`qa/results/g4_3/pentest_scope.md`).
- **Production ingress HSTS & CSP tightening:** Remove `localhost:*` / `127.0.0.1:*` from production `connect-src` in `web/nginx.conf`.
- **LLM adversarial prompts:** Re-run with live quota once available.
