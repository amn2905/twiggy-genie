# Resume Instructions — Twiggy Genie Production Completion

Read `qa/results/production_completion/PROGRESS.md` first. Do **not** repeat G4.2, G4.2.1, G4.2.2, G4.3, G5 prep, or G6 disposable rehearsal unless relevant code, Dockerfiles, dependencies, or environment changed.

## Current State (`2026-12-27`)
- **Branch / HEAD:** `main` @ `35d7d6e` (synced with `origin/main`).
- **Uncommitted changes (preserve):** `web/Dockerfile`, `qa/results/g4_2/FINAL_RELEASE_READINESS.md`, `qa/results/g4_2_2/`, `qa/results/g4_3/`, `qa/results/production_completion/`.
- **QA stack:** All `6` `twiggy-qa-*` containers stopped; all `5` Docker volumes preserved.
- **Dev DB (`twiggy_genie`):** `120 | 3000 | 1 | 1 | 0003_group_orders_and_language` (untouched).
- **Pending owner approvals:** See `FINAL_PRODUCTION_READINESS.md` §3.

## First Incomplete Tasks on Resumption
1. Once owner commits hygiene + `web/Dockerfile`, optionally run `git rm --cached web/test-results/.last-run.json` and harden `commerce-api`'s `validate_production_safety()` (`WEATHER_ENABLED`, `LOG_LEVEL=DEBUG`, localhost `DATABASE_URL`, `http://` CORS).
2. Once owner approves LLM quota → run `python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65` + live Playwright Journey D (EN & Hinglish).
3. Once owner approves staging infra (G7) → push images to private registry, rebuild `web` with staging `VITE_*` URLs, re-run Trivy on registry digests, execute `0004`/`0005` on staging after verified backup, run 21-item staging acceptance + authorized pentest (`qa/results/g4_3/pentest_scope.md`).
4. Request explicit G8 production approval using `FINAL_PRODUCTION_READINESS.md`, then execute deploy and create `production_deployment_report.md`.
