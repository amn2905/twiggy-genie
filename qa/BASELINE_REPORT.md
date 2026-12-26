# Twiggy Genie — Pre-Production QA Baseline Report

- **Timestamp:** `2026-12-26T10:15:00+05:30`
- **Baseline Git Commit:** `12d646e` (`docs: update README with project overview and tech stack badges`)
- **Remote Origin:** `https://github.com/amn2905/twiggy-genie.git`
- **Working Tree Before QA:** Clean (`git status -s` empty)
- **Previous Historical Eval Baseline (Archived, NOT Current Commit):** `evaluations/results/report.json` (`eval-20261222T031805Z-147a7f`, pre-hardening `openai/gpt-oss-120b` — `40 PASS / 0 FAIL / 0 PARTIAL / 0 BLOCKED`)
- **Environment State:** Recorded **before modifying any application source file**.

## 1. Host & Infrastructure Condition

| Check | Result | Notes |
| --- | --- | --- |
| Docker Desktop Engine | **STOPPED (Blocker)** | Pipe `//./pipe/dockerDesktopLinuxEngine` unavailable; last daemon log `2026-12-24T03:12:35Z`. Must be started interactively before live `twiggy_genie_qa` containers, PostgreSQL 18.6, MCP E2E, Groq live agent, and Playwright E2E can execute. |
| `docker-compose.yml` syntax | PASS (`exit 0`) | Validated via `docker compose config -q` |
| `docker-compose.eval.yml` syntax | PASS (`exit 0`) | Validated via `docker compose -f docker-compose.eval.yml config -q` |
| Isolated QA compose | Created | `docker-compose.qa.yml` (`twiggy-genie-qa`, DB `twiggy_genie_qa`, volume `twiggy_qa_pgdata`, ports `5434/8200/8201/8202/5175`) |
| Node.js / npm | `v20.20.0` / `11.11.1` | Sufficient for `web/`; MCP Inspector v2 requires Node `>=22.23.4` |
| Python (host) | `3.14.7` | Containers use `python:3.12-slim` |
| Ruff linter | Not installed | Host environment only |
| Playwright Chromium | Installed | `chromium-1260` present in local cache |
| Official dataset (`data/raw/twiggy_genie_v1/`) | Present | `restaurants.json` (35,463 B), `dishes.json` (720,446 B), `intents.json` (8,788 B), CSVs, `README.md` |
| `.env` presence (keys only) | Verified | All required keys `SET` (no values printed or inspected); unused key `AGENT_MAX_TOOL_STEPS` present |

## 2. Baseline Static Quality & Build Checks

| Check | Command | Result | Details |
| --- | --- | --- | --- |
| Python syntax | `python -m compileall -q commerce-api/app mcp-server/app genie-agent/app evaluations` | PASS (`exit 0`) | No syntax errors across Python packages |
| TypeScript check | `npm --prefix web run typecheck` | PASS (`exit 0`) | Zero strict TS errors |
| Production build | `npm --prefix web run build` | PASS (`exit 0`) | `dist/assets/index-4P5aa7Xj.js` (`933.53 kB`, gzip `279.47 kB`), `dist/assets/index-CLgvGIzv.css` (`30.18 kB`). Warnings: CSS minify `.\[-\:\\s\]{-: s}` and chunk `> 500 kB`. |
| Frontend unit tests | `npm --prefix web run test` | PASS (`16/16`) | 6 test files (`security`, `parser`, `voice`, `ToolExecutionTrace`, `OrderPreviewCard`, `auth`) in `12.10s` |
| `npm audit` (`web/`) | `npm --prefix web audit --json` | **6 advisories** | 2 critical (dev), 3 high (1 prod `zod`, 2 dev), 1 moderate (dev); all require SemVer-major upgrades |
| Tracked-file secret scan | Custom regex scan (`304` files) | CLEAN (`0` real leaks) | 3 synthetic fake test literals in `adversarial_runner.py` & `test_unit_security_and_state.py` |
| `web/dist` secret scan | Custom regex scan | CLEAN (`0` real leaks) | `sk-` hits matched Tailwind CSS class strings (`mask-image-linear/radial/conic-from-pos`) |

## 3. Dependency Vulnerability Baseline (`npm audit`)

| Package | Scope | Severity | Advisory | Fix Path | Action |
| --- | --- | --- | --- | --- | --- |
| `zod` (`<4.6.6`) | **prod** | HIGH | `GHSA-mrhx-c7xc-m3w5` (CWE-770 memory exhaustion on oversized collections) | `zod@4.6.7` (major) | Documented; avoid blind major break during QA |
| `vitest` (`<=4.1.10`) / `tinypool` (`<=2.1.1`) | dev | CRITICAL | `GHSA-5gmw-xhrv-c9v3`, `GHSA-85c8-ppgw-ccpr` (CWE-1321/94) | `vitest@4.1.12` (major) | Documented; dev-only test runner |
| `@vitest/mocker` (`<=4.1.11`) | dev | MODERATE | `GHSA-82fw-gwwq-j7x9`, `GHSA-qxg6-89mg-rqv8` | `vitest@4.1.12` (major) | Documented; dev-only |
| `jsdom` (`20.0.0–27.0.0`) / `parse5` (`<8.1.1`) | dev | HIGH | `GHSA-wp8c-jm64-5g84` (CWE-248 DoS) | `jsdom@29.1.1` (major) | Documented; dev-only |

## 4. Baseline Code & Security Audit Findings (Pre-Fix)

| ID | Severity | Location | Finding |
| --- | --- | --- | --- |
| `QA-001` | **CRITICAL** | `commerce-api/app/api/routes/profile.py:25` | `PATCH /api/profile` uses `get_current_user` instead of `get_current_jwt_user`, allowing opaque `tg_mcp_*` bearer tokens (even read-only) to clear `allergens`, switch `diet` to `nonveg`, and raise `default_budget`. |
| `QA-002` | **HIGH** | `commerce-api/app/api/deps.py:98`, `cart.py`, `checkout.py`, `orders.py`, `mcp-server/app/actions.py` | MCP token `scopes` (`mcp:read` vs `mcp:order`) are persisted and returned internally but never enforced on write/order/cancel/approval endpoints. |
| `QA-003` | **HIGH** | `commerce-api/app/api/routes/groups.py:300-340` | `stream_group_events` SSE loop never re-checks that the subscribed member still exists in `group_order_members`, allowing removed guests/members to keep receiving live events for up to 6 minutes. |
| `QA-004` | **HIGH** | `commerce-api/app/services/group_service.py:1138-1208` | `approve_group_budget` / `approve_group_high_value` skip live item/price/open-status revalidation; `confirm_group_checkout` checks `group.status == "PLACED"` instead of strictly requiring `CHECKOUT_PENDING`. |
| `QA-005` | MEDIUM | `commerce-api/app/services/group_service.py:528` | Authenticated members joining a group can supply `diet`/`allergens` that weaken their saved profile (e.g., `allergens: []`). |
| `QA-006` | MEDIUM | `commerce-api/app/services/weather_service.py:100-145` | Fabricates `datetime.now(timezone.utc)` when Open-Meteo omits `current.time`; lacks `math.isfinite()` checks for `NaN`/`Inf` and explicit `-90..90`/`-180..180` coordinate validation. |
| `QA-007` | MEDIUM | `genie-agent/app/agent/confirmation_gate.py:111` | Voice confirmation fails closed for `stt_confidence < 0.70`, but accepts `stt_confidence is None` (when browsers omit confidence scores). |
| `QA-008` | MEDIUM | `genie-agent/app/agent/safety.py:158` | `wrap_untrusted_tool_output` does not escape `<`/`>` inside JSON strings, allowing XML-delimiter breakout (`</untrusted_tool_data>`). |
| `QA-009` | MEDIUM | `web/src/features/genie/GeniePage.tsx:457-464` | Preview card clear logic only checks exact `"cancel"`, leaving stale preview UI visible after semantic Hindi/Hinglish declines (`"nahi"`, `"mat karo"`). |
| `QA-010` | MEDIUM | `web/package.json` | High-severity `zod` prod advisory (`GHSA-mrhx-c7xc-m3w5`); dev advisories in `vitest`/`jsdom`. |
| `QA-011` | LOW | `mcp-server/app/logging/setup.py:15`, `genie-agent/app/observability/logging.py` | `mcp-server` secret regex omits `gsk_`, `tg_inv_`, `tg_grp_`; `genie-agent` does not attach `_SecretScrubFilter` to `uvicorn.access`. |
| `QA-012` | LOW | `commerce-api/app/services/auth_service.py:117` | Login skips Argon2id when email does not exist (timing side-channel). |
| `QA-013` | LOW | `commerce-api/app/services/group_service.py:720`, `checkout_service.py:514` | Runtime `assert` checks (can be stripped with `python -O`). |
| `QA-014` | LOW | `web/src/features/groups/GroupRoomPage.tsx:66,284` | Menu query capped at `page_size: 50`; clipboard write does not catch permission rejection. |
| `QA-015` | LOW | `web/tsconfig.tsbuildinfo`, `commerce-api/app/main.py:63`, `.env` | Build info artifact tracked in Git; stale `Phase 1`/`Phase 2` docstrings; unused `AGENT_MAX_TOOL_STEPS` in `.env`; CSS minify warning `.\[-\:\\s\]`; `933.53 kB` single JS bundle; default `Asia/Kolkata` timezone fallback for non-dataset cities. |
