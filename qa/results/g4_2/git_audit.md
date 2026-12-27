# Twiggy Genie — G4.2 Phase 1: Repository & Git Audit

- **Audit date:** `2026-12-27`
- **Branch:** `main` (tracking `origin/main` at `https://github.com/amn2905/twiggy-genie.git`)
- **HEAD:** `9bc8b81` (`feat: add distributed SSE connection limits and production hardening configurations`)
- **Commit `1b87a12` ancestor check:** `git merge-base --is-ancestor 1b87a12 HEAD` → exit `0` (**confirmed part of current `main` history**, parent of `9bc8b81`).
- **Working tree at audit start:** **Clean** (`0` staged, `0` unstaged, `0` untracked).
- **Development DB baseline:** `120 restaurants | 3000 dishes | 1 user | 1 order | alembic=0003_group_orders_and_language` (untouched).

## Commit Inventory (Latest 5)

| Commit | Subject | Notes |
| --- | --- | --- |
| `9bc8b81` | `feat: add distributed SSE connection limits and production hardening configurations` | Contains remaining G4.1 Compose/Nginx/UI/test/evidence changes (`22` files) |
| `1b87a12` | `feat: add order tracking routes and real-time SSE streaming support` | Contains G4.1 validators, distributed Redis SSE leases, and eval classifier (`8` files) |
| `2ff9d3a` | `docs: add preference memory guide, production runbook, and QA test results` | Contains G4 fixes & evidence (`27` files) |
| `0482fee` | `docs: add authenticated SSE live order tracking and evaluation results` | G3 docs & eval results |
| `6bc948b` | `feat: add authenticated live order tracking SSE stream and database events` | G3 implementation |

## File-by-File Hygiene Findings

| Path | Category | Finding & Recommendation |
| --- | --- | --- |
| `web/test-results/.last-run.json` | Accidental generated artifact | Tracked Playwright output; `web/test-results/` is missing from `.gitignore`. Do not delete in G4.2 without approval (tracked file); add `web/test-results/` and `playwright-report/` to `.gitignore` in a future approved hygiene commit and `git rm --cached web/test-results/.last-run.json`. |
| `qa/results/eval_gemini_40_g3/.eval_checkpoint.json` | Generated checkpoint | Safe resumable checkpoint, duplicated alongside finalized `report.json`. Retain for provenance; consider ignoring `*.eval_checkpoint.json` for future runs. |
| `qa/results/g4_intent40_retry/.eval_checkpoint.json` | Generated checkpoint | Same as above. |
| `evaluations/results/history/groq_run_1_baseline/.eval_checkpoint.json` | Historical checkpoint | Preserved baseline artifact; leave untouched. |
| `qa/results/` (`19` dirs) | Historical QA evidence | All preserved intact (`adversarial_g3`, `eval_*`, `external_mcp_acceptance`, `g4_*`, `live_order_tracking_eval`, `preference_memory_eval`, `trivy`). |
| `commerce-api/tests/`, `mcp-server/tests/`, `genie-agent/tests/`, `evaluations/tests/` | Automated tests | No duplicate tests found; clean separation of unit, validator, migration, SSE lease, and error-classifier suites. |
| Secrets / caches / dumps | `.gitignore` audit | Zero tracked `.env`, `*.dump`, `__pycache__/`, `.pytest_cache/`, or `data/raw/` files. |

## Documentation Consistency Notes

- `docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`, `docs/G4_2_PRODUCTION_DEPLOYMENT_PLAN.md`, and `docs/G4_2_EXTERNAL_VERIFICATION.md` created in G4.2 to formalize deployment/migration/external checks.
- No destructive Git commands (`reset`, `clean`, `stash`, `checkout`) were run.
