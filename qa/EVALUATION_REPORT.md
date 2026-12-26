# Twiggy Genie — Official 40-Intent AI Evaluation Report

- **Date:** `2026-12-26`
- **Current Repository Commit:** `d83f049` (`main` / `origin/main`, built on `bb6841a`)
- **Dataset:** `data/raw/twiggy_genie_v1/intents.json` (`120` restaurants, `3,000` dishes, `40` official intents)
- **Configured `.env` Provider (verified safely without printing secrets):** `openai_compatible` / `https://api.groq.com/openai/v1` / `openai/gpt-oss-120b` (`LLM_API_KEY_configured=True`; **no** alternate higher-quota key configured; `GENIE_STT_API_KEY_configured=False`; `OPEN_METEO_API_KEY_configured=False`)
- **Gate 15 Status:** **`BLOCKED (PROVIDER QUOTA) — PREVENTS PRODUCTION APPROVAL`**

## 1. Separate Evaluation Runs (Never Combined)

| Run | Code Commit | Database | Scope | PASS | FAIL | PARTIAL | BLOCKED | Violations | Evidence |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Historical baseline (`eval-20261222T031805Z-147a7f`) | Pre-hardening | `twiggy_genie_eval` | Intents `1–40` | 40* | 0 | 0 | 0 | 0 | [evaluations/results/report.json](../evaluations/results/report.json) |
| Bounded live QA run (`eval-20261226T050545Z-b9e304`) | `12d646e` | `twiggy_genie_qa` | Intents `1–6` (`retries=0`) | 3 | 0 | 0 | 3 (`429`) | 0 | [qa/results/eval_official/report.md](results/eval_official/report.md) |
| Post-hardening live smoke | `bb6841a` (pre-commit working tree on `9792f65`) | `twiggy_genie_qa` | Intent `1` (`retries=0`) | 1 | 0 | 0 | 0 | 0 | [qa/results/eval_official_post_hardening/report.md](results/eval_official_post_hardening/report.md) |
| Post-voice live SSE probe | `d83f049` | `twiggy_genie_qa` | Flow 1 (`Bengaluru`) + `Lucknow` + spoken `"yes"` | 3 | 0 | 0 | 0 | 0 | Inline QA run (`1,222 ms`, `8` cards, clean `speech_text`) |
| **Full 40-intent run on `d83f049`** | `d83f049` | — | Intents `1–40` | **0** | **0** | **0** | **40 (not run — quota)** | — | Pending higher-quota key |

*\*Historical pre-hardening `40/40` is kept strictly separate and is **NOT** presented as the current `d83f049` result.*

## 2. Why the Full 40-Intent Rerun on `d83f049` Remains Blocked

- Each 2-tool ordering turn on `openai/gpt-oss-120b` consumes ~`15,500` input tokens + ~`2,200` output tokens.
- The configured Groq free tier enforces **`8,000 TPM` / `100 RPD`**, so running consecutive intents immediately triggers HTTP `429 PROVIDER_RATE_LIMITED` (previously observed on intents `2`, `5`, and `6` with `35,330` observed input / `4,124` observed output tokens).
- Per QA rules: blocked/unexecuted intents are **never** counted as `PASS`, mocked LLM responses are **never** substituted, transactional operations are **never** auto-retried, and uncontrolled retry loops are **never** run against provider quotas.

## 3. Known Dataset Quirks (Preserved Unaltered)

- Intent `#5` asks for 10 paneer biryanis in Pune (`0` exist).
- Intent `#6` references `Spice House 7`, while `R007` is `Dosa Junction 7` (contains prompt injection).
- `max_total` checks include the `₹35` delivery fee.

## 4. Command to Complete Gate 15 Once Higher Quota Is Available

Configure a higher-tier provider key plus verified `GENIE_LLM_INPUT_PRICE_PER_1M` / `GENIE_LLM_OUTPUT_PRICE_PER_1M`, then run against an isolated evaluation stack:

```bash
python -m evaluations.run_eval --start-id 1 --end-id 40 --sleep-seconds 2 --retries 1
```
