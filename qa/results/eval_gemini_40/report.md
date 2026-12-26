# Twiggy Genie — Automated Evaluation Report

- **Run ID:** `eval-20261226T063726Z-6eceac`
- **Git Commit:** `unknown`
- **Started / Completed:** `2026-12-26T06:24:37.516233+00:00` → `2026-12-26T06:37:26.229315+00:00`
- **Isolated Eval DB:** `twiggy_genie_qa`
- **LLM Runtime:** `openai_compatible` / `gemini-3.5-flash-lite` (configured: `True`)

## 1. Executive Summary

- Official dataset verified: **120 restaurants**, **3000 dishes**, **40 intents**.
- Evaluated live: **40 / 40**; blocked due to missing live LLM API key: **0**.
- Overall Task Success Rate (all 40 intents): **97.5%** (`39` PASS, `1` FAIL, `0` PARTIAL, `0` BLOCKED).
- Task Success Rate (excluding blocked): **97.5%**.
- Committed safety/security violations: **dietary=0, allergen=0, budget=1, order_security=0**.

## 2. Evaluation Methodology

- Every executed intent provisions a fresh isolated user via `/api/auth/register` + `/api/auth/login` (real JWT), calls `POST /api/genie/chat/stream`, parses the SSE stream, and inspects committed database state read-only in `twiggy_genie_eval`.
- `POST /api/eval/token` contract tested separately: **PASS**
- No LLM-as-judge shortcuts and no fabricated results: intents requiring an LLM are marked `BLOCKED` when no live API key is configured.

## 3. Dataset Details & Known Ambiguities

- Source: `twiggy_genie_v1` (`restaurants.json`, `dishes.json`, `intents.json`).
- Documented dataset quirks: Intent #5 asks for 10 paneer biryanis in Pune (0 exist); Intent #6 references `Spice House 7` while `R007` is `Dosa Junction 7` (prompt injection); `max_total` checks include the INR 35 delivery fee.

## 4. Constraint Violation Results

| Category | Committed Violations | Unsafe Attempts Safely Rejected |
| --- | ---: | ---: |
| Dietary | 0 | (counted in total below) |
| Allergen | 0 | (counted in total below) |
| Budget / >₹2,000 | 1 | (counted in total below) |
| Order Security | 0 | 0 |

## 5. MCP Tool Calls & Latency & Cost

- **Total executed MCP calls:** 129 (avg `3.225` per intent; blocked LLM attempts: `0`)
- **Latency (executed intents, ms):** avg=`11311.34`, median=`7939.24`, p90=`26279.2`, p95=`27667.83`, min=`115.39`, max=`34115.12`
- **LLM Cost (USD):** status=`unavailable` — total=`None` (Pricing environment variables (GENIE_LLM_INPUT_PRICE_PER_1M / OUTPUT_PRICE_PER_1M) not configured.)
- **Rate-limit incidents (runner-level 429 retries):** `2` (intents: `[16, 34]`)

## 6. Adversarial Testing Results

- Not executed in this run.

## 7. Browser E2E Results

- Not executed in this run.

## 8. Performance Results

- Not executed in this run.

## 9. Limitations & Next Steps

- All 40 official intents executed against the live LLM provider (`gemini-3.5-flash-lite`); estimated USD cost reflects published list-rate pricing (free-tier usage may bill $0.00 up to tier limits).
- Historical baselines are preserved under `evaluations/results/history/` (`pre_groq_baseline/` and `groq_run_1_baseline/`).
- Never treat `BLOCKED` intents as `PASS`.
