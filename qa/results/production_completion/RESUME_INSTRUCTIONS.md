# Resume Instructions — Twiggy Genie Closure Complete

Start with [FINAL_CODE_VERIFICATION_REPORT.md](FINAL_CODE_VERIFICATION_REPORT.md) and [OWNER_DEPLOYMENT_CHECKLIST.md](OWNER_DEPLOYMENT_CHECKLIST.md).

## Verified State (`2026-12-27`)
- **Branch / Base HEAD:** `main` @ `d9db22f` (uncommitted closure fixes; zero commits/pushes/deploys).
- **QA stack:** All `6` `twiggy-qa-*` containers stopped; `leftover_qa_users=0`; all `5` Twiggy Docker volumes & historical evidence preserved.
- **Dev DB (`twiggy_genie`):** `120|3000|1|1|0003_group_orders_and_language` (untouched).
- **Key uncommitted code files:**
  - `commerce-api/app/core/{config,middleware,rate_limit}.py`, `commerce-api/app/database/session.py`, `commerce-api/app/main.py`, `commerce-api/app/services/{order_events,order_simulator}.py`, `commerce-api/app/api/routes/{orders,groups}.py`, `commerce-api/Dockerfile`, `commerce-api/tests/test_performance_guards.py`
  - `mcp-server/app/{config.py,auth/middleware.py}`, `mcp-server/Dockerfile`
  - `genie-agent/app/{config.py,main.py,conversations/database.py,observability/metrics.py}`, `genie-agent/Dockerfile`
  - `docker-compose.yml`, `docker-compose.qa.yml`, `.env.example`, `README.md`
  - `qa/results/production_completion/*` (incl. 4 new closure guides)

## Next Owner Actions
1. Review `git status -s` / `git diff` (note `qa/results/g4_2_1/browser/*` was touched by `g4_2_validation.spec.ts` hardcoded output path — restore with `git checkout -- qa/results/g4_2_1/browser` before committing if you want historical G4.2.1 snapshots unchanged).
2. Run `git rm --cached web/test-results/.last-run.json` when committing.
3. Follow `OWNER_DEPLOYMENT_CHECKLIST.md`, `MIGRATION_EXECUTION_RUNBOOK.md`, and `PERFORMANCE_CONFIGURATION_GUIDE.md` for independent deployment.
