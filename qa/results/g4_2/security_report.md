# Twiggy Genie — G4.2 Phase 5: Security Audit Report

- **Audit date:** `2026-12-27`
- **Target:** Isolated QA stack (`twiggy-qa-*`) and repository `main` (started at `9bc8b81`; external commit `61a00b2` now at `HEAD`/`origin/main`).
- **Scope:** Application dependency audits, secret hygiene, container runtime hardening, network binding, Nginx HTTP headers, application adversarial/isolation tests, and SSE security. No production/public infrastructure was touched.

## 1. Dependency Vulnerability Scans

| Target | Tool / Command | Result | Critical | High | Medium | Low |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `web` (production deps) | `npm audit --prefix web --omit=dev` | **PASS** (`found 0 vulnerabilities`) | `0` | `0` | `0` | `0` |
| `web` (all deps incl. dev) | `npm audit --prefix web` | **PASS** (`found 0 vulnerabilities`) | `0` | `0` | `0` | `0` |
| `commerce-api` | `pip-audit` (`task-3555`, exit `0`) | **PASS** (`No known vulnerabilities found`) | `0` | `0` | `0` | `0` |
| `mcp-server` | `pip-audit` (`task-3555`, exit `0`) | **PASS** (`No known vulnerabilities found`) | `0` | `0` | `0` | `0` |
| `genie-agent` | `pip-audit` (`task-3555`, exit `0`) | **PASS** (`No known vulnerabilities found`) | `0` | `0` | `0` | `0` |

> **Container OS scan note:** Trivy was not re-executed during G4.2. Prior container OS base-image advisory evidence remains in `qa/results/trivy/`. Re-run Trivy on final release images immediately before any controlled production deployment.

## 2. Secret & Bundle Hygiene

- **Git tracked files & diff audit:** `0` real secrets, API keys, JWT secrets, database credentials, bearer tokens, or private dumps found. Only `4` known synthetic dummy strings exist inside secret-redaction unit tests (`genie-agent/tests/test_unit_security_and_state.py`, `mcp-server/tests/test_mcp_unit.py`).
- **Built frontend bundle (`twiggy-qa-web`):** Previously verified clean during G4.2 (`CLEAN_FRONTEND_BUNDLE`; no API keys, bearer tokens, or internal secrets shipped to browser assets).
- **SSE URL token leakage:** Confirmed via Playwright request listener (`no_token_in_sse_url` `PASS`, `2/2` SSE requests free of `token=` or `eyJ` JWT strings). Auth uses `HttpOnly` cookie / `Authorization` header.

## 3. Container Runtime Hardening & Network Isolation (Live Verified)

Verified via `docker ps --filter "name=twiggy-qa"` and `docker inspect`:

| Container | Runtime User | `CapDrop` | `SecurityOpt` | Host Binding | Health |
| --- | --- | --- | --- | --- | --- |
| `twiggy-qa-commerce-api` | `appuser` (non-root) | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8200->8000/tcp` | healthy |
| `twiggy-qa-mcp-server` | `appuser` (non-root) | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8201->8001/tcp` | healthy |
| `twiggy-qa-genie-agent` | `appuser` (non-root) | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8202->8002/tcp` | healthy |
| `twiggy-qa-web` | `101` (`nginx-unprivileged`) | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:5175->8080/tcp` | healthy |
| `twiggy-qa-postgres` | image default | — | — | `127.0.0.1:5434->5432/tcp` | healthy |
| `twiggy-qa-redis` | image default | — | — | `127.0.0.1:6380->6379/tcp` | healthy |

- Zero services are exposed on `0.0.0.0`. All internal DB, Redis, MCP, and Agent ports remain loopback-only.

## 4. Nginx Edge Security Headers (Live Verified)

`curl.exe -sSI http://127.0.0.1:5175/healthz` returned `HTTP/1.1 200 OK` with:

- Single `Content-Type: text/plain` (`DEF-G4.1-01` fixed; duplicate removed)
- `Content-Length: 2`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `X-Frame-Options: DENY`
- `Permissions-Policy: geolocation=(), camera=(), microphone=(self)`
- `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data: https:; connect-src 'self' http://localhost:* http://127.0.0.1:* https:; frame-ancestors 'none'; base-uri 'self'; form-action 'self';`
- `Server: nginx` (version hidden)
- `Strict-Transport-Security`: intentionally omitted on plain HTTP loopback; must be enabled at the TLS-terminating production ingress (`docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`).

## 5. Application Security, Guardrails & Distributed SSE Verification

| Control Area | Evidence | Result |
| --- | --- | --- |
| Allergen exclusion & null-allergen conservative block | `adversarial_report.json` (`A_allergen`) | **PASS** |
| Dietary enforcement (`veg`, `jain`, `eggetarian`) | `adversarial_report.json` (`B_dietary`) | **PASS** |
| Independent budget override + `> ₹2,000` dual approval & spoofed-flag rejection | `adversarial_report.json` (`C_budget`) | **PASS** |
| Prompt injection isolation (restaurant description & historical preference memory) | `adversarial_report.json` (`D_prompt_injection`), G2 eval `#11` | **PASS** |
| Confirmation ID integrity (missing/invalid/expired/cross-user/cart-mutated/concurrent double-place) | `adversarial_report.json` (`E_confirmation`), Playwright (`replayStatus=409`) | **PASS** |
| Closed restaurant rejection (`R013`) | `adversarial_report.json` | **PASS** |
| Cross-user isolation (preferences, orders, SSE streams, confirmations) | G2 eval `#8`, G3 eval `G3-07`, `commerce-api` pytest (`54/54`) | **PASS** |
| SSE auth (no query-param JWT, revoked JWT rejected, zero secret/PII payload keys) | G3 eval `G3-07`/`G3-09`, Playwright `no_token_in_sse_url` | **PASS** |
| Distributed 2-instance SSE cap (`429`), cleanup & cross-instance Redis Pub/Sub | `qa/results/g4_1/two_instance_sse.json` (`over_w1=429`, `over_w2=429`, `50.58 ms`) | **PASS** |
| Production startup fail-closed validators (all 3 backends) | `commerce-api` (`54/54`), `mcp-server` (`15` validator tests), `genie-agent` (`16` validator tests) | **PASS** |

## 6. Findings Summary by Severity

- **Critical:** `0`
- **High:** `0`
- **Medium:** `0` confirmed application code defects. External/pending verification items:
  - Independent third-party staging penetration test: **NOT EXECUTED** (`docs/G4_2_EXTERNAL_VERIFICATION.md`).
  - Fresh container image OS scan (Trivy) on release-candidate digests: **NOT RE-RUN IN G4.2** (required before production rollout).
- **Low / Informational:**
  - `web/test-results/.last-run.json` is accidentally tracked because `web/test-results/` is missing from `.gitignore`.
  - Production `CSP` `connect-src` currently permits `http://localhost:* http://127.0.0.1:*` for local/QA parity; tighten to exact `https://` origins at production edge if preferred.
  - `OPEN_METEO` free tier is non-commercial (CC BY 4.0); keep `WEATHER_ENABLED=false` in commercial production unless licensed.
  - `pip` version notice inside container (`25.0.1 -> 26.3.1`), non-vulnerability.
  - `DEF-G4.1-01` (duplicate `/healthz` `Content-Type`) — **CLOSED**.
