# Twiggy Genie — G4.2 Final Release-Readiness Assessment

- **Assessment date:** `2026-12-27`
- **Repository:** `https://github.com/amn2905/twiggy-genie.git` (`main`)
- **Starting HEAD / Final HEAD:** Started G4.2 at `9bc8b81` (`1b87a12` confirmed ancestor). During G4.2 an external commit `61a00b2` was committed/pushed to `origin/main` (containing G4.2 docs, `web/nginx.conf`, `web/src/app/providers.tsx`, `git_audit.md`, adversarial and preference reports). No commits, pushes, or deployments were performed by the agent.
- **Final Release Decision:** **`CONDITIONALLY READY`** *(Not yet approved for unattended public production launch until the listed external gates & owner approvals close.)*

---

## 1. Executive Summary

Twiggy Genie passes **every deterministic functional, architectural, guardrail, migration-drill, dependency-audit, and container-hardening gate** executed in G4.2 (`0` Critical and `0` High code/dependency vulnerabilities). It is **not** unconditionally ready for public launch because live LLM Intent #40 and live browser Genie chat remain `BLOCKED` by Gemini free-tier HTTP `429` quota, physical microphone/TTS hardware checks and Cursor desktop checks are `BLOCKED`, an independent third-party staging pentest has not been executed, Trivy OS image scans were not re-run in G4.2, and production hosting/domain/paid-LLM/migration approvals remain open.

## 2. Readiness Breakdown by Dimension

| Dimension | Status | Basis |
| --- | :---: | --- |
| **Functional Readiness (Deterministic)** | **PASS** | `commerce-api` `54/54`, `mcp-server` `24/24`, `genie-agent` `38/38` (`4` env-gated skips), `vitest` `30/30`, G2 `12/12`, G3 `12/12`, external MCP `2025-11-25` (`8/8` tools), Playwright core flows working |
| **Functional Readiness (Live LLM)** | **BLOCKED** | Pre-G2/Post-G2 historical `40/40`; Post-G3 `39/40` (`#40` `PROVIDER_RATE_LIMITED`); G4 Journey D `BLOCKED` HTTP `429`; `0` Gemini calls in G4.2 |
| **Security Readiness (Automated)** | **PASS** | `npm audit=0`, `pip-audit=0` (`3/3` services), `19/19` adversarial, `0` real secrets, non-root `CapDrop=[ALL]` + `no-new-privileges:true`, loopback bindings, single `Content-Type` + security headers |
| **Security Readiness (External)** | **PENDING** | Third-party staging pentest `NOT EXECUTED`; Trivy base-image re-scan pending on release digests |
| **Operational Readiness** | **PASS** *(docs ready)* | Multi-replica Redis Pub/Sub + ZSET SSE leases verified (`429` cap, `50.58 ms` cross-instance cancel); `0004`/`0005` + `pg_dump -Fc` drill verified; runbook & deployment plan complete |
| **External / Hardware Readiness** | **BLOCKED** | Physical Chrome/Edge/Android/iOS mic & TTS tests `BLOCKED`; Cursor desktop `BLOCKED` (`Cursor.exe` absent); MCP Inspector Web UI/CLI `PASS` (M3) |
| **Deployment Approvals** | **OPEN** | Hosting, domains/TLS, managed DB/Redis, paid LLM tier, `WEATHER_ENABLED`, and dev/prod `0004`/`0005` migration execution all `[APPROVAL REQUIRED]` |

## 3. Complete Test Execution Matrix

| Suite / Gate | Passed | Failed | Skipped | Blocked | Result | Evidence |
| --- | ---: | ---: | ---: | ---: | :---: | --- |
| Commerce API (`pytest tests`) | `54` | `0` | `0` | `0` | **PASS** | `regression_report.md` |
| MCP Server (`pytest tests`, incl. `15` prod validators) | `24` | `0` | `0` | `0` | **PASS** | `regression_report.md` |
| Genie Agent (`pytest tests`, incl. `16` prod validators) | `38` | `0` | `4` | `0` | **PASS** *(env skips)* | `regression_report.md` |
| Eval Classifier (`test_error_classification.py`) | `16` | `0` | `0` | `0` | **PASS** | `regression_report.md` |
| External MCP (`verify_external_mcp.py`, `2025-11-25`) | `13` | `0` | `0` | `0` | **PASS** | `regression_report.md` |
| Adversarial Safety (`run_adversarial`) | `19` | `0` | `0` | `0` | **PASS** | `adversarial/adversarial_report.json` |
| G2 Preference Memory (`run_preferences_eval.py`) | `12` | `0` | `0` | `0` | **PASS** | `preferences/report.md` |
| G3 Live Order Tracking (`run_order_tracking_eval.py`) | `12` | `0` | `0` | `0` | **PASS** | `order_tracking/report.md` |
| Distributed 2-Instance SSE (reused G4.1) | `10` | `0` | `0` | `0` | **PASS** | `qa/results/g4_1/two_instance_sse.json` |
| Frontend `tsc --noEmit` + Vitest + `vite build` | `30` | `0` | `0` | `0` | **PASS** | `minor_defects.md` |
| Playwright `g4_2_validation.spec.ts` (strict) | `12` | `2`\* | `0` | `0` | **PARTIAL** | `browser_validation_report.md` |
| `npm audit` (prod & full) | `0` vulns | `0` | `0` | `0` | **PASS** | `security_report.md` |
| `pip-audit` (`commerce`, `mcp`, `genie`) | `0` vulns | `0` | `0` | `0` | **PASS** | `security_report.md` |
| Live LLM Official 40-Intent / Intent #40 / Journey D | `0` *(G4.2)* | `0` | `0` | `3` | **BLOCKED** | `live_llm_report.md` |
| Physical Voice Mic / TTS (4 platforms) | `0` | `0` | `0` | `3` | **BLOCKED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |
| Cursor Desktop MCP Client | `0` | `0` | `0` | `1` | **BLOCKED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |
| Third-Party Staging Penetration Test | `0` | `0` | `0` | `1` | **NOT EXECUTED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |

*\*Playwright strict failures explained in `browser_validation_report.md`: (1) `sonner_toast_clears_header` measured mid-slide-in animation (`toastTop=49.04` vs `headerBottom=56`), while settled screenshots `200ms` later confirm clean clearance; (2) `zero_console_errors` captured expected Chromium HTTP logs from intentional `401` (logout/session check) and `409` (confirmation-replay block) probes, with `0` `pageerror`s and `0` unexpected JS errors.*

## 4. Security Findings by Severity

- **Critical:** `0`
- **High:** `0`
- **Medium:** `0` confirmed app-code vulnerabilities. Open external checks: independent staging pentest (`NOT EXECUTED`) and fresh Trivy OS image scan on release digests.
- **Low / Informational:** `web/test-results/.last-run.json` tracked due to missing `.gitignore` entry; `HSTS` deferred to TLS production ingress; `OPEN_METEO` non-commercial license (`WEATHER_ENABLED=false` unless licensed); `CSP` `connect-src` localhost allowances for local/QA parity; `pip 25.0.1 -> 26.3.1` upgrade notice.

## 5. Minor Defect & Cosmetic Register

- **`DEF-G4.1-01` (Nginx duplicate `Content-Type` on `/healthz`):** **FIXED & VERIFIED** (single `Content-Type: text/plain` confirmed live).
- **`DEF-G4.1-02` (Sonner toast overlap with `56px` header):** **FIXED (visual confirmation)**; add short settle wait in `g4_2_validation.spec.ts` before measuring `boundingBox()`.
- **Cosmetic (Low, non-blocking):** `genie_mobile_390x844.png` shows minor bottom clipping of the wrapped 2-line composer placeholder inside `390px` width.

## 6. Architecture & Contract Preservation

- `web` → `commerce-api` / `genie-agent` (via Nginx same-origin proxy, `proxy_buffering off`); zero direct browser calls to PostgreSQL or MCP.
- `genie-agent` → `mcp-server` (`/mcp`, Streamable HTTP `2025-11-25`) → `commerce-api` → PostgreSQL.
- Exact `8` MCP tools preserved (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- `mcp-server` contains zero direct PostgreSQL drivers/connections.
- Shared Redis coordinates rate limiting, Pub/Sub SSE delivery, and distributed ZSET SSE connection leases.

## 7. Database Migration & Dev DB Preservation Status

- **QA/Test DB (`twiggy_genie_qa`, `twiggy_genie_qa_test`):** At `0005_order_events` / `g001_genie_initial`. Drill `0003 → 0004 → 0005 → 0003 → 0005` and `pg_dump -Fc` (`217K`) + restore verified (`120 | 3000 | 0 orphans`).
- **Destructive-downgrade warning:** Downgrading past `0004`/`0005` permanently drops `user_preferences`, `preference_learning_enabled`, and `order_events`.
- **Dev DB (`twiggy_genie`):** Untouched at `120 restaurants | 3000 dishes | 1 user | 1 order | alembic=0003_group_orders_and_language` (verified post-teardown).

## 8. Live LLM, Voice, External Client & Pentest Blockers

1. **Paid/refreshed LLM quota:** Execute `python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65` and live Playwright Journey D (English + Hinglish).
2. **Physical voice testing:** Complete manual checklist in `docs/G4_2_EXTERNAL_VERIFICATION.md` on desktop Chrome/Edge, Android Chrome, and iOS Safari.
3. **Cursor desktop MCP verification:** Install/run on a workstation with Cursor using `docs/MCP_INTEGRATION.md`.
4. **Independent staging pentest & fresh Trivy scan:** Execute authorized pentest per `docs/G4_2_EXTERNAL_VERIFICATION.md` scope and scan final image digests with Trivy.

## 9. Conditions Required Before Unconditional Production Launch

1. Approve hosting providers, domains, TLS ingress (with HSTS), managed PostgreSQL (`sslmode=require`), managed Redis (`rediss://`), and log/alert sinks (`docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`).
2. Provision paid/higher-TPM LLM capacity (or approve provider change) and pass live Intent #40 + live browser Journey D.
3. Complete physical voice acceptance (or formally scope launch as text-primary / voice-beta).
4. Set `ORDER_SIM_ENABLED=false` and `WEATHER_ENABLED=false` (unless Open-Meteo commercial license obtained) in production secrets.
5. Run fresh Trivy scan on release digests and resolve/accept any HIGH/CRITICAL OS advisories.
6. Complete independent staging penetration test and resolve any High/Critical findings.
7. Approve & execute `0004`/`0005` migration runbook with verified backup/PITR (`docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`).
8. Clean repo hygiene in an approved commit: add `web/test-results/` and `playwright-report/` to `.gitignore`, untrack `web/test-results/.last-run.json`, and add animation settle wait + expected-status filter to `web/e2e/g4_2_validation.spec.ts`.

## 10. Operational & Rollback Summary

- **Health checks:** `commerce-api` `/health` & `/api/health/database`; `mcp-server` `/health` & `/ready`; `genie-agent` `/health` & `/health/ready`; `web` `/healthz` (`200`, `text/plain`).
- **Rollback:** Prefer image rollback while keeping additive `0004`/`0005` tables intact. Only run `alembic downgrade` with explicit approval and a fresh verified backup (`docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`).

## 11. Known Non-Blocking Limitations

- Live LLM free-tier Gemini HTTP `429` limits throughput (not a code defect; requires paid TPM for multi-user prod).
- Mobile `390×844` composer placeholder wraps & clips slightly at bottom edge.
- `web/e2e/g4_2_validation.spec.ts` strict assertions report `2` false-positive timing/expected-HTTP flags as documented above.

## 12. Git Hygiene & Evidence Preservation

- `qa/results/` (all `19+` historical directories) and Docker volume `twiggy-genie-qa_twiggy_qa_pgdata` preserved intact.
- Disposable QA users cleaned; all `6` `twiggy-qa-*` containers stopped cleanly after verification.
- Zero destructive Git commands executed; zero agent commits, pushes, or public deployments performed.

## 13. Formal Go / No-Go Verdict

**Verdict: `CONDITIONALLY READY`**

- **Controlled staging deployment for final live-LLM / pentest / voice validation:** **GO** (once staging infrastructure & LLM quota are approved).
- **Unattended public production launch:** **NO-GO** until Conditions 1–7 above are closed and signed off.
