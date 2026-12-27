# Twiggy Genie — G4.2 Final Release-Readiness Assessment

- **Assessment date:** `2026-12-27` *(revised after G4.2.1 final defect closure & fresh Trivy `v0.77.0` scan)*
- **Repository:** `https://github.com/amn2905/twiggy-genie.git` (`main`)
- **HEAD / `origin/main`:** `fc16df9` (G4.2 started at `9bc8b81`; external commits `61a00b2` and `fc16df9` landed on `main`; G4.2.1 changes remain uncommitted). No commits, pushes, or deployments were performed by the agent.
- **Final Release Decision:** **`NOT READY`** *(Revised from G4.2 `CONDITIONALLY READY` solely because the fresh G4.2.1 Trivy `v0.77.0` scan identified **`6 CRITICAL` and `13 HIGH` real unpatched `nginx 1.28.2-r1` CVEs** in `twiggy-genie-qa-qa-web:latest`, all fixed in `1.28.3-r10`. Application code, Python backend images, guardrails, DB migrations, and all G4.2.1 UI/E2E/hygiene defects are closed. Rebuilding `web` with `--pull --no-cache` to pull `nginx >= 1.28.3-r10` and confirming `0` Critical/High on Trivy restores `CONDITIONALLY READY` status pending external gates.)*

---

## 1. Executive Summary

Twiggy Genie passes **every deterministic functional, architectural, guardrail, migration-drill, frontend-dependency, and Python-dependency gate** executed in G4.2 and G4.2.1 (`16/16` Playwright validation PASS, `30/30` Vitest PASS, `0` npm/pip vulnerabilities, `0` Alpine OS CVEs across all 3 Python backend images). **However, release status is revised to `NOT READY`** because the fresh G4.2.1 Trivy `v0.77.0` scan found **`6 CRITICAL`, `13 HIGH`, `13 MEDIUM`, and `1 LOW` genuine CVEs in the cached `nginx 1.28.2-r1` package** inside `twiggy-genie-qa-qa-web:latest` (all upstream-fixed in `1.28.3-r10`; no automatic upgrade was performed per G4.2.1 rules). Live LLM Intent #40 and Journey D (`BLOCKED` HTTP `429`), physical voice checks (`BLOCKED`), Cursor desktop (`BLOCKED`), third-party staging pentest (`NOT EXECUTED`), and hosting/migration approvals also remain open. See [`qa/results/g4_2_1/defect_closure_report.md`](../g4_2_1/defect_closure_report.md) and [`qa/results/g4_2_1/trivy_report.md`](../g4_2_1/trivy_report.md).

## 2. Readiness Breakdown by Dimension

| Dimension | Status | Basis |
| --- | :---: | --- |
| **Functional Readiness (Deterministic)** | **PASS** | `commerce-api` `54/54`, `mcp-server` `24/24`, `genie-agent` `38/38` (`4` env-gated skips), `vitest` `30/30`, G2 `12/12`, G3 `12/12`, external MCP `2025-11-25` (`8/8` tools), Playwright core flows working |
| **Functional Readiness (Live LLM)** | **BLOCKED** | Pre-G2/Post-G2 historical `40/40`; Post-G3 `39/40` (`#40` `PROVIDER_RATE_LIMITED`); G4 Journey D `BLOCKED` HTTP `429`; `0` Gemini calls in G4.2 |
| **Security Readiness (Automated)** | **FAIL (`qa-web` OS pkg)** | `npm audit=0`, `pip-audit=0`, `19/19` adversarial, `0` secrets, `0` OS CVEs in 3 Python images (stale `setuptools 70.3.0` SBOM; runtime `84.2.1`), **BUT `qa-web` has `6C/13H/13M/1L` real `nginx 1.28.2-r1` CVEs** (`1.28.3-r10` fixes all) |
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
| Playwright `g4_2_validation.spec.ts` (G4.2.1 final) | `16` | `0` | `0` | `0` | **PASS** | `qa/results/g4_2_1/browser_validation_report.md` |
| Trivy `v0.77.0` (`qa-commerce`, `qa-mcp`, `qa-genie`) | `0` OS CVEs | `0` *(3 stale SBOM)* | `0` | `0` | **PASS** *(SBOM note)* | `qa/results/g4_2_1/trivy_report.md` |
| Trivy `v0.77.0` (`qa-web`, `nginx 1.28.2-r1`) | `0` | `33` (`6C/13H/13M/1L`) | `0` | `0` | **FAIL** | `qa/results/g4_2_1/trivy_report.md` |
| `npm audit` (prod & full) | `0` vulns | `0` | `0` | `0` | **PASS** | `security_report.md` |
| `pip-audit` (`commerce`, `mcp`, `genie`) | `0` vulns | `0` | `0` | `0` | **PASS** | `security_report.md` |
| Live LLM Official 40-Intent / Intent #40 / Journey D | `0` *(G4.2)* | `0` | `0` | `3` | **BLOCKED** | `live_llm_report.md` |
| Physical Voice Mic / TTS (4 platforms) | `0` | `0` | `0` | `3` | **BLOCKED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |
| Cursor Desktop MCP Client | `0` | `0` | `0` | `1` | **BLOCKED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |
| Third-Party Staging Penetration Test | `0` | `0` | `0` | `1` | **NOT EXECUTED** | `docs/G4_2_EXTERNAL_VERIFICATION.md` |

*\*Playwright strict failures explained in `browser_validation_report.md`: (1) `sonner_toast_clears_header` measured mid-slide-in animation (`toastTop=49.04` vs `headerBottom=56`), while settled screenshots `200ms` later confirm clean clearance; (2) `zero_console_errors` captured expected Chromium HTTP logs from intentional `401` (logout/session check) and `409` (confirmation-replay block) probes, with `0` `pageerror`s and `0` unexpected JS errors.*

## 4. Security Findings by Severity

- **Critical (`6` — `qa-web` image):** Real installed `nginx 1.28.2-r1` CVEs (`CVE-2026-113425`, `CVE-2026-121810`, `CVE-2026-123007`, `CVE-2026-123633`, `CVE-2026-42945`, `CVE-2026-97205`), all fixed in `1.28.3-r1`/`1.28.3-r8`.
- **High (`13` — `qa-web` image; `0` real backend/app High):** All `13` in installed `nginx 1.28.2-r1` (fixed in `<= 1.28.3-r8`). Backend `setuptools 70.3.0` (`CVE-2025-47273`) proven stale base-image SBOM false positive (runtime `84.2.1` in all 3 Python containers).
- **Medium (`13` — `qa-web` image):** All `13` in installed `nginx 1.28.2-r1` (fixed in `<= 1.28.3-r10`). External check pending: independent staging pentest (`NOT EXECUTED`).
- **Low / Informational:** `1` Low `nginx 1.28.2-r1` CVE (`CVE-2026-28753`); `HSTS` deferred to TLS production ingress; `OPEN_METEO` non-commercial license (`WEATHER_ENABLED=false` unless licensed); `CSP` `connect-src` localhost allowances for local/QA parity; `web/test-results/.last-run.json` index untrack pending owner commit (`.gitignore` updated in G4.2.1).

## 5. Minor Defect & Cosmetic Register

- **`DEF-G4.1-01` (Nginx duplicate `Content-Type` on `/healthz`):** **FIXED & VERIFIED**.
- **`DEF-G4.1-02` (Sonner toast overlap on desktop & mobile `<AppHeader>`):** **FIXED & VERIFIED** in G4.2.1 (`offset={{ top: 72 }}`, `mobileOffset={{ top: 128 }}`; `16/16` Playwright PASS).
- **Mobile composer placeholder clipping (`390×844`):** **FIXED & VERIFIED** in G4.2.1 (`clientHeight=62, scrollHeight=62`).
- **Logout `401` refetch race:** **FIXED & VERIFIED** in G4.2.1 (`enabled: Boolean(user)` + `qc.cancelQueries()`; `0` `401`s on logout).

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

**Verdict: `NOT READY`** *(current unpatched `qa-web` image digest `sha256:fb5441016262...` carries `6 CRITICAL` + `13 HIGH` real `nginx 1.28.2-r1` CVEs)*

- **Production deployment of current image digests:** **NO-GO** until `web` is rebuilt with `--pull --no-cache` (`nginx >= 1.28.3-r10`), re-scanned clean with Trivy, and Conditions 1–7 above are closed.
- **Reclassification path:** Once the `web` image refresh passes Trivy (`0 CRITICAL`, `0 HIGH`), status returns to **`CONDITIONALLY READY`** for approved staging validation (live LLM Intent #40/Journey D, physical voice, Cursor desktop, and authorized staging pentest).
