# Twiggy Genie — G4.2.2 Container Security & Connectivity Report

- **Date:** `2026-12-27`
- **Target:** Isolated QA stack (`twiggy-qa-*`, `QA_ORDER_SIM_ENABLED=true`) running patched `qa-web` (`nginx 1.28.3-r12`)

## 1. Container Runtime Hardening & Loopback Isolation (Live Verified)

| Container | Runtime User | `CapDrop` | `SecurityOpt` | Host Binding | Health | Image ID |
| --- | --- | --- | --- | --- | :---: | --- |
| `twiggy-qa-commerce-api` | `appuser` | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8200->8000/tcp` | healthy | `sha256:624990671d0e...` |
| `twiggy-qa-mcp-server` | `appuser` | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8201->8001/tcp` | healthy | `sha256:f7a2775bd262...` |
| `twiggy-qa-genie-agent` | `appuser` | `[ALL]` | `[no-new-privileges:true]` | `127.0.0.1:8202->8002/tcp` | healthy | `sha256:41b4c07c55b0...` |
| **`twiggy-qa-web`** | **`101` (`nginx`)** | **`[ALL]`** | **`[no-new-privileges:true]`** | **`127.0.0.1:5175->8080/tcp`** | healthy | **`sha256:54a335c5945e...`** |
| `twiggy-qa-postgres` | image default | — | — | `127.0.0.1:5434->5432/tcp` | healthy | `postgres:18.6` |
| `twiggy-qa-redis` | image default | — | — | `127.0.0.1:6380->6379/tcp` | healthy | `redis:7-alpine` |

Zero ports bound to `0.0.0.0`. Nginx worker processes started cleanly under UID `101` with zero permission errors.

## 2. HTTP Health, Security Headers & Reverse-Proxy Verification

| Endpoint | Result | Verified Details |
| --- | :---: | --- |
| `HEAD http://127.0.0.1:5175/healthz` | **PASS** | `200 OK`, `Server: nginx`, single `Content-Type: text/plain`, `Content-Length: 2`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy: geolocation=(), camera=(), microphone=(self)`, `Content-Security-Policy` |
| `HEAD http://127.0.0.1:5175/` | **PASS** | `200 OK`, `Content-Type: text/html`, `799` bytes, security headers present |
| `GET http://127.0.0.1:5175/api/health/database` *(proxied)* | **PASS** | `200 OK`, `connected=true`, `twiggy_genie_qa`, `PostgreSQL 18.6`, `latency_ms=3.83` |
| `GET http://127.0.0.1:5175/api/genie/conversations` *(proxied)* | **PASS** | `HTTP=401` (forwarded cleanly to Genie Agent; auth enforced) |
| `GET http://127.0.0.1:8202/health/ready` | **PASS** | `status=ready`, `database_ok=true`, `commerce_api_ok=true`, `mcp_server_ok=true`, `encryption_configured=true`, `llm_configured=true`, `stt_configured=false` |
| `GET http://127.0.0.1:8201/ready` | **PASS** | `status=ready`, `commerce_api_reachable=true` |
| `HEAD http://127.0.0.1:5175/assets/AppHeader-C7vOpwOr.js` | **PASS** | `200 OK`, `application/javascript`, `2578` bytes |
| SSE proxy & reconnect (`Playwright`) | **PASS** | `proxySseStatus=200`, `hasPlaced=true`, offline drop → reconnect → `Completed`, `no_token_in_sse_url` |

## 3. Low / Informational Observations (Non-Blocking)

- `location /assets/` emits two `Cache-Control` lines (`max-age=31536000` from `expires 1y;` and `public, immutable` from `add_header`) and omits server-level security headers due to Nginx `add_header` inheritance inside nested `location` blocks (applies only to static JS/CSS chunks; HTML and API routes carry full security headers). Consider consolidating `expires`/`add_header` in a future cleanup.
- `Strict-Transport-Security` intentionally deferred to TLS-terminating production ingress.
- `CSP` `connect-src` retains localhost allowances for local/QA parity; tighten to exact `https://` origins for production.
