# Twiggy Genie — Automated Evaluation & QA Framework

Isolated, reproducible evaluation framework covering the official 40-intent dataset (`twiggy_genie_v1`), adversarial security tests (Tests A–F), MCP contract validation, performance checks, and Playwright browser E2E testing.

## Isolation Safeguard

Evaluations **never** run against the development database (`twiggy_genie`). `evaluations/config.py` fails closed unless `EVAL_DATABASE_URL` explicitly targets an isolated database (`twiggy_genie_eval`, `*_eval`, or `*_test`).

## Commands

```powershell
# 1. Start isolated evaluation stack (separate Postgres container, volume & ports)
docker compose -f docker-compose.eval.yml up -d --build

# 2. Apply Commerce API & Genie Agent migrations on twiggy_genie_eval
docker compose -f docker-compose.eval.yml exec eval-commerce-api python -m alembic upgrade head
docker compose -f docker-compose.eval.yml exec eval-genie-agent python -m alembic upgrade head

# 3. Seed official dataset (120 restaurants, 3,000 dishes)
docker compose -f docker-compose.eval.yml exec eval-commerce-api python -m app.scripts.seed_dataset

# 4. Run evaluation suites (inside isolated Python container on twiggy-genie-eval network)
python -m evaluations.run_eval
python -m evaluations.run_adversarial
python -m evaluations.run_perf
python -m evaluations.reports.generate

# 5. Browser E2E against isolated eval web (http://localhost:5174)
$env:E2E_WEB_URL = "http://localhost:5174"
npm --prefix web run test:e2e
```

## Outputs (`evaluations/results/`)

- `report.json` — full structured metrics and per-intent results
- `report.md` — readable summary report
- `results.csv` — tabular per-intent results
- `failures.json` — every `FAIL` / `PARTIAL` / `BLOCKED` entry with reason
- `adversarial_report.json` — Tests A–F results
- `browser_e2e_report.json` — Playwright browser E2E results
- `performance_report.json` — concurrent throughput & latency results
- `run_metadata.json` — Git commit hash, dataset version, runtime/pricing config

## Honest Reporting Policy

- Without a real `GENIE_LLM_API_KEY`, the 34 LLM-dependent official intents are reported honestly as **`BLOCKED`** (`LIVE_LLM_KEY_NOT_CONFIGURED`) and never marked as passed.
- Cost is reported as **`unavailable`** unless both provider-reported token usage and pricing env vars (`GENIE_LLM_INPUT_PRICE_PER_1M`, `GENIE_LLM_OUTPUT_PRICE_PER_1M`) are configured.
