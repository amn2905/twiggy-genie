# Twiggy Genie — G4.2.2 Final Release-Readiness Assessment

- **Assessment date:** `2026-12-27`
- **Repository:** `https://github.com/amn2905/twiggy-genie.git` (`main`, local HEAD `35d7d6e`; G4.2.2 changes uncommitted)
- **Final Release Classification:** **`CONDITIONALLY READY`** *(Upgraded from G4.2.1 `NOT READY` after eliminating all `33` `nginx 1.28.2-r1` CVEs — patched `qa-web` image `sha256:54a335c5945e...` now runs `nginx 1.28.3-r12` on Alpine `3.23.8` with **`0` Critical, `0` High, `0` Medium, `0` Low, `0` Unknown, and `0` secrets**.)*

## 1. Gate Summary

| Dimension | Status | Evidence |
| --- | :---: | --- |
| **Nginx Security Remediation (`qa-web`)** | **PASS** | `nginx 1.28.2-r1` → `1.28.3-r12` (`70` → `31` pkgs); Trivy `v0.77.0`: **`0C / 0H / 0M / 0L / 0U`**, `0` secrets (`trivy_final_report.md`) |
| **Backend Images (G4.2.1 scan, unchanged)** | **PASS** *(SBOM note)* | `0` Alpine OS CVEs, `0` secrets; 3 stale `setuptools 70.3.0` SBOM alerts reconciled against live runtime `84.2.1` |
| **App Dependencies (`npm audit` / `pip-audit`)** | **PASS** | `0` vulnerabilities across `web` and all 3 Python services (G4.2/G4.2.1; zero deps changed in G4.2.2) |
| **Container Hardening & Network Isolation** | **PASS** | All 4 app containers non-root (`appuser` / UID `101`), `CapDrop=[ALL]`, `no-new-privileges:true`, all 6 QA ports `127.0.0.1` loopback only |
| **Frontend Regression & Playwright E2E** | **PASS** | `tsc --noEmit`, Vitest `9/9` (`30/30`), `vite build` (`11.42s`), Playwright **`16/16 PASS`** (`0` `401`s, `1` expected replay `409`) |
| **Proxy, Genie, MCP & SSE Connectivity** | **PASS** | `/healthz`, `/api/health/database`, `/api/genie/conversations` (`401`), `genie-agent` `/health/ready`, `mcp-server` `/ready`, SSE reconnect |
| **Database & Evidence Preservation** | **PASS** | Dev DB `twiggy_genie` untouched at `120 | 3000 | 1 | 1 | 0003_group_orders_and_language`; QA evidence & volumes preserved |

## 2. Separate Open Requirements Before Unattended Public Production Launch

1. **Live LLM validation:** Paid/higher-TPM LLM quota + pass official Intent #40 and live browser Journey D (EN & Hinglish) — currently **`BLOCKED`** (Gemini HTTP `429`).
2. **Physical voice acceptance:** Manual mic/TTS testing across desktop Chrome/Edge, Android Chrome, and iOS Safari — currently **`BLOCKED`** (no physical audio hardware).
3. **Cursor desktop MCP verification:** Install/verify on a host with Cursor (MCP Inspector & Python SDK `2025-11-25` already `PASS`) — currently **`BLOCKED`**.
4. **Independent staging penetration test:** Authorized third-party pentest per `docs/G4_2_EXTERNAL_VERIFICATION.md` — currently **`NOT EXECUTED`**.
5. **Production hosting, TLS & config approval:** Approve cloud hosts, domains, TLS ingress (with HSTS), managed Postgres (`sslmode=require`), managed Redis (`rediss://`), log/alerting sinks, `ORDER_SIM_ENABLED=false`, and `WEATHER_ENABLED=false` (unless Open-Meteo commercial license obtained) (`docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`).
6. **Database migration approval:** Backup/PITR + approved execution of `0004_preference_memory` and `0005_order_events` per `docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`.
7. **Hygiene follow-ups (Low, non-blocking):** Run `git rm --cached web/test-results/.last-run.json` in an approved commit; optionally consolidate `Cache-Control` and `add_header` security headers inside `location /assets/` in `web/nginx.conf`.

## 3. Formal Verdict

**Verdict: `CONDITIONALLY READY`**

- **Controlled staging deployment for live LLM, voice, and authorized pentest validation:** **GO** (once staging infrastructure & LLM quota are approved).
- **Unattended public production launch:** **NO-GO** until Items 1–6 above are closed and signed off.
- **No production deployment was executed in G4.2.2.**
