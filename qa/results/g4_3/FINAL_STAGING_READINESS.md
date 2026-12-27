# Twiggy Genie — G4.3 Final Controlled Staging Readiness Assessment

- **Assessment date:** `2026-12-27`
- **Repository / HEAD:** `https://github.com/amn2905/twiggy-genie.git` (`main` @ `35d7d6e`, synced with `origin/main`; existing uncommitted edits `web/Dockerfile`, `qa/results/g4_2/FINAL_RELEASE_READINESS.md`, `qa/results/g4_2_2/`, and new `qa/results/g4_3/` preserved).
- **Final Classification:** **`CONDITIONALLY READY`** *(Not yet `READY FOR CONTROLLED STAGING DEPLOYMENT` until staging hosting, TLS/HSTS, managed DB/Redis, secrets, `WEATHER_ENABLED=false`, and rebuilt staging `web` URLs are approved and provisioned. Zero Critical/High code or container-image blockers remain.)*

## 1. Readiness Separation Matrix

| Readiness Domain | Status | Evidence Summary |
| --- | :---: | --- |
| **Engineering Readiness** | **PASS** | `commerce-api` `54/54`, `mcp-server` `24/24`, `genie-agent` `38/38` (`4` env skips), classifier `16/16`, G2 `12/12`, G3 `12/12`, 2-inst SSE `10/10`, Vitest `30/30`, Playwright `16/16` (`0` `401`s, `1` expected replay `409`), external MCP SDK/Inspector `2025-11-25` (`8/8` tools) |
| **Security Readiness (Automated)** | **PASS** *(SBOM documented)* | `npm audit=0`, `pip-audit=0`, `19/19` adversarial, `qa-web` (`nginx 1.28.3-r12`, `sha256:54a335c5945e...`) Trivy `0C/0H/0M/0L/0U` + `0` secrets; 3 backend images freshly re-scanned in G4.3 (`0` OS CVEs, `0` secrets; `setuptools 70.3.0` forensically proven `pip 26.3.1` `_vendor/vendor.txt` metadata with live runtime `84.2.1` — `backend_sbom_discrepancy_report.md`); non-root `appuser`/UID `101`, `CapDrop=[ALL]`, `no-new-privileges:true`, loopback bindings |
| **Infrastructure Readiness** | **PARTIAL (`[APPROVAL REQUIRED]`)** | Compose & fail-closed validators ready (`ORDER_SIM_ENABLED=false` enforced); staging hosts/domains/TLS/HSTS/managed Postgres+Redis/secret manager/monitoring/backups not yet provisioned; validator gap noted in `commerce-api` (`WEATHER_ENABLED`, `LOG_LEVEL=DEBUG`, localhost `DATABASE_URL`); `web` image must be rebuilt with staging URLs (`production_infrastructure_readiness.md`) |
| **External Validation Readiness** | **`BLOCKED` / `NOT EXECUTED`** | Live LLM Intent #40 & Journey D EN/Hinglish **`BLOCKED`** (HTTP `429` quota); physical voice/TTS **`BLOCKED`** (no audio hardware); Cursor Desktop **`NOT EXECUTED`** (`Cursor.exe` absent); staging pentest **`NOT EXECUTED`** (scope ready in `pentest_scope.md`) |
| **Database Migration Readiness** | **PASS (review & drill)** / **APPROVAL OPEN** | `0004` & `0005` reviewed line-by-line (additive, metadata-only default, sub-second DDL, destructive-downgrade warning), QA `217K` `pg_dump -Fc` + restore drill verified; **dev DB untouched** at `120 | 3000 | 1 | 1 | 0003_group_orders_and_language` (`database_migration_readiness.md`) |

## 2. Git, Artifact & Evidence Review

- **Working tree preserved (zero commits/pushes/merges/deletions):**
  - Modified: `web/Dockerfile` (`nginx` unpinned & patched to `1.28.3-r12`), `qa/results/g4_2/FINAL_RELEASE_READINESS.md`
  - Untracked: `qa/results/g4_2_2/` (7 reports + build log + Trivy JSON + Playwright JSON/screenshots), `qa/results/g4_3/` (10 reports + 3 fresh backend Trivy JSONs)
- **Generated artifact hygiene:** Root `.gitignore` now ignores `web/test-results/`, `web/playwright-report/`, `test-results/`, `playwright-report/`, and `blob-report/`. Tracked `web/test-results/.last-run.json` remains clean (unmodified) pending owner's next commit (`git rm --cached web/test-results/.last-run.json`).
- **QA stack & volumes:** All `6` `twiggy-qa-*` containers stopped cleanly; all `5` Docker volumes and all prior `qa/results/` evidence preserved intact.
- **Dev DB (`twiggy_genie`):** Verified live at `120 | 3000 | 1 | 1 | 0003_group_orders_and_language`.

## 3. Conditions to Move from `CONDITIONALLY READY` → Controlled Staging Deployment → Production

### To enter Controlled Staging (`READY FOR CONTROLLED STAGING DEPLOYMENT`):
1. Approve & provision staging host, domains, TLS 1.2+/1.3 + HSTS, managed Postgres (`sslmode=require`), managed Redis (`rediss://`), secret manager, and log/alert sinks.
2. Set `APP_ENV=production` (or staging equivalent with `validate_production_safety()`), `ORDER_SIM_ENABLED=false`, and **`WEATHER_ENABLED=false`** explicitly (until `commerce-api` validator enforces it or commercial Open-Meteo license is acquired).
3. Push all 4 images to a private registry, record **registry manifest digests**, rebuild `web` with staging URLs, and re-run Trivy against pushed registry digests.
4. Capture verified staging DB backup & execute `0004`/`0005` per `database_migration_readiness.md`.

### To enter Unattended Public Production (after Staging):
5. Close live LLM acceptance (Intent #40 + Journey D EN/Hinglish) on paid/higher-TPM quota (`live_llm_acceptance_plan.md`).
6. Complete physical voice acceptance across target devices (or formally scope voice as beta) (`voice_acceptance_plan.md`).
7. Complete Cursor Desktop MCP verification if Cursor support is claimed (`cursor_mcp_verification.md`).
8. Complete authorized third-party staging penetration test & close any Critical/High findings (`pentest_scope.md`).

> **Strict honesty attestation:** Prepared test plans (`live_llm_acceptance_plan.md`, `voice_acceptance_plan.md`, `cursor_mcp_verification.md`, `pentest_scope.md`) are **not** completed tests. No production deployment, DB migration, public exposure, Git commit/push, or fabricated test result occurred in G4.3.
