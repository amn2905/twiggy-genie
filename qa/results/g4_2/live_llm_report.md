# Twiggy Genie — G4.2 Phase 4: Live LLM Evaluation Report

## Status: **BLOCKED (quota conservation & prior HTTP 429)**

Per G4.2 execution constraints, **zero** new external Gemini API calls were executed during G4.2 because:
1. Prior live runtime calls hit Gemini free-tier HTTP `429` (`PROVIDER_RATE_LIMITED`).
2. Antigravity coding-model quota is constrained, so repeated provider retries were intentionally skipped.
3. No runtime LLM provider change was made (remains `openai_compatible` / `gemini-3.5-flash-lite`).

## Preserved Historical Live Evaluation Evidence

| Run | Run ID | PASS | FAIL | PARTIAL | BLOCKED | Violations | MCP Calls | Avg / P95 Latency |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| Pre-G2 Audit | `eval-20261227T015504Z-c4122e` | `40` | `0` | `0` | `0` | `0/0/0/0` | `129` | `9.38 s` / `23.24 s` |
| Post-G2 | `eval-20261227T024228Z-d9d299` | `40` | `0` | `0` | `0` | `0/0/0/0` | `135` | `14.75 s` / `40.98 s` |
| Post-G3 | `eval-20261227T031428Z-a0f381` | `39` | `0` | `0` | `1` *(Intent #40: `PROVIDER_RATE_LIMITED`)* | `0/0/0/0` | `123` | `6.36 s` / `13.42 s` |
| G4 Intent #40 Retry | `qa/results/g4_intent40_retry/` | `0` | `1` *(pre-G4.1 `ConnectError` misclassified)* | `0` | `0` | `0/0/0/0` | `0` | `7.56 s` |

## Outstanding Live-LLM-Dependent Items (All Honestly Marked `BLOCKED`)

1. **Official Intent #40 (`"egg fried rice please"`, egg-allergy refusal/alternative)** — `BLOCKED` (`PROVIDER_RATE_LIMITED`).
2. **Browser Journey D (English `"Show me my latest order status"`)** — `BLOCKED` (`PROVIDER_RATE_LIMITED`, prior screenshot `qa/results/g4_browser_e2e/journey_d_genie_chat.png`).
3. **Browser Journey D (Hinglish `"Yaar kuch veg South Indian options batao budget ke andar"`)** — `BLOCKED` (`PROVIDER_RATE_LIMITED`).

## Infrastructure Error Classification Fix Verified (Zero LLM Calls)

- `evaluations/runners/intent_runner.py` (`1b87a12`) now classifies `429`, `401`/`403`, `ConnectError`, `TimeoutException`, `502`/`503`/`504`, and unexpected exceptions as `BLOCKED` with explicit `error_category` (`PROVIDER_RATE_LIMIT`, `PROVIDER_AUTH`, `NETWORK_CONNECTION`, `TIMEOUT`, `SERVICE_UNAVAILABLE`, `UNEXPECTED_INTERNAL`), never as functional assertion `FAIL` or `PASS`.
- Verified deterministically in `evaluations/tests/test_error_classification.py` (`16/16 PASS`).

## Next Action When Paid/Refreshed Quota Is Available

```powershell
python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65
```

Do not switch providers or treat `BLOCKED` items as `PASS` without live verified execution.
