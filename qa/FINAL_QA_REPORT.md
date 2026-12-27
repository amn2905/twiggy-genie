# Twiggy Genie — Final Production Readiness & Release Decision Report

- **Date:** `2026-12-26`
- **Base Pushed Commit:** `d83f049` (`main` / `origin/main`, on hardening checkpoint `bb6841a`)
- **Public Deployment Performed:** **NO**
- **Development Database (`twiggy_genie`):** **UNTOUCHED** (`120` restaurants, `3,000` dishes, `1` user, `0` orders)
- **Final Release Decision:** **`NOT READY FOR PRODUCTION`**

## 1. Executive Summary

Container security investigation and remediation are **complete and verified**:
- All 3 Python services migrated from `python:3.12-slim` (Debian `13.8`, `53` unfixed OS findings / `16` unique CVEs) to **digest-pinned `python:3.12-alpine` (`Alpine 3.25.1`)** using `--only-binary=:all:` pure `musllinux` wheels, `apk upgrade --no-cache`, `"setuptools>=78.1.1"` (`84.2.1` verified installed), non-root `appuser`, and native `HEALTHCHECK` → **`0` OS CVEs, `0` runtime PyPI CVEs, `0 CRITICAL`, `0 SECRETS`**.
- `web/Dockerfile` digest-pinned (`node:20-alpine`, `nginx:1.27-alpine`), strict `npm ci`, `apk upgrade --no-cache` → **`0 HIGH, 0 CRITICAL, 0 FIXABLE, 0 SECRETS`** (down from `77 HIGH + 3 CRITICAL`).
- Reproducible scan scripts saved at [scan_containers.sh](scripts/scan_containers.sh) and [summarize_trivy.py](scripts/summarize_trivy.py), with raw JSON evidence under `qa/results/trivy/`.
- **Rejected alternative:** `python:3.12-slim-bookworm` (Debian `12.15`) was tested and rejected (`87 HIGH, 2 CRITICAL`).
- **Stale SBOM reconciled:** Trivy's remaining `setuptools@70.3.0` line originates solely from Docker's upstream attestation SBOM (`Target: Python`, `PkgPath: None`), while runtime `pip show setuptools` proves **`84.2.1`**.

## 2. Non-Overlapping Verified Test Matrix (Alpine QA Stack)

| Component / Gate | Environment | Suite / Evidence | Result |
| --- | --- | --- | --- |
| `commerce-api` | Alpine `python:3.12-alpine` | `pytest` (`twiggy_genie_qa_test`) | Effective **`40/40` PASS** (`39/40` w/ RL disabled + `1/1` cookie/CSRF/prod-validator w/ RL enabled) |
| `mcp-server` | Alpine `python:3.12-alpine` | `pytest` (unit + live Streamable HTTP E2E) | **`9/9` PASS** (`5/5` E2E + `4/4` unit) |
| `genie-agent` | Alpine `python:3.12-alpine` | `pytest` (unit + NLU + STT + live LLM + real-MCP E2E) | **`23/23` PASS** (`19` unit + `1` live Gemini + `3` real-MCP E2E incl. fee-inclusive budget & substitution) |
| External MCP interop | Host HTTP JSON-RPC → `:8201/mcp` | `verify_external_mcp.py` (`2025-11-25`) | **`8/8` tools PASS** (`inputSchema` & `outputSchema` `8/8`, `401` & confirmation rejections verified; Inspector/Cursor/Claude Desktop GUI pending) |
| `web` unit & build | `node:20-alpine` / host | Vitest `v4.1.12` + `tsc --noEmit` + Vite build | **`23/23` PASS** (`7` files) |
| Playwright E2E | Alpine QA stack (`127.0.0.1:5175`) | `qa_comprehensive.spec.ts` | **`20/20` PASS** (`32.8s`, `35/35` viewports, `11/11` a11y clean; not re-run in backend-only audit turn) |
| Adversarial & safety | Alpine QA stack | `evaluations.run_adversarial` | **`19/19` PASS** (`0` violations) |
| Official 40-intent eval (prior) | Alpine QA stack (`gemini-3.5-flash-lite`) | `eval-20261226T063726Z-6eceac` ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)) | `39 PASS / 1 FAIL / 0 PARTIAL / 0 BLOCKED` (`97.5%`, Intent `#1` `₹307 > ₹300`, no order placed) |
| **Official 40-intent eval (audit)** | Alpine QA stack (`gemini-3.5-flash-lite`) | `eval-20261227T015504Z-c4122e` ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)) | **`40 PASS / 0 FAIL / 0 PARTIAL / 0 BLOCKED`** (`100.0%`, `0/0/0/0` violations, `129` MCP calls; UX caveat: intents `[1, 15, 34, 40]` hit 8-call turn limit) |
| Dependency audits | `npm` + `pip-audit` + Trivy | [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md) | `npm`: **`0`**, `pip-audit`: **`0`**, Trivy OS CVEs: **`0`** across all 4 images |
| Secret scan | Tracked repo (`352` files) | Regex secret & email audit | **`0` real leaks** |
| Dev DB integrity | `twiggy_genie` | Read-only SQL | `120 \| 3000 \| 1 \| 1` (untouched by QA; QA used `twiggy_genie_qa`) |

## 3. Mandatory Gates Still Blocking Production Approval

1. **Official 40-intent AI evaluation (`Gate 15`):** Closed on live Gemini `gemini-3.5-flash-lite` post-fix (`eval-20261227T015504Z-c4122e`: **`40/40` PASS, `0/0/0/0` violations**). Follow-up UX polish: reduce tool retries so intents `[1, 15, 34, 40]` avoid hitting the 8-call turn limit ([EVALUATION_REPORT.md](EVALUATION_REPORT.md)).
2. **Physical voice hardware acceptance (`Gate 9`):** Desktop Chrome/Edge, Android Chrome, and iOS Safari mic/speaker testing requires human execution ([VOICE_TEST_REPORT.md](VOICE_TEST_REPORT.md)).
3. **Independent third-party penetration test (`Gate 17`):** Not yet executed ([EXTERNAL_PENTEST_SCOPE.md](EXTERNAL_PENTEST_SCOPE.md)).
4. **Hosted production cloud infrastructure (`Gate 18`):** TLS/WAF, `COOKIE_SECURE=true`, managed secrets/rotation, private DB/Redis, Neon PITR backups + restore drill, monitoring/alerting, `WEATHER_ENABLED=false` (or licensed Open-Meteo), and upgrading `web` to non-EOL Alpine / `nginxinc/nginx-unprivileged:8080` ([PRODUCTION_DEPLOYMENT_RUNBOOK.md](../docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)).
