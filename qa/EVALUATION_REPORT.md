# Twiggy Genie — Official 40-Intent AI Evaluation Report

- **Date:** `2026-12-26`
- **Base Repository Commit:** `3abaadb` (`main` / `origin/main`, plus local Gemini `extra_content` / `thought_signature` + `404` + key-redaction integration edits)
- **Dataset:** `data/raw/twiggy_genie_v1/intents.json` (`120` restaurants, `3,000` dishes, `40` official intents)
- **Active `.env` Provider (no secrets printed):** `openai_compatible` / `https://generativelanguage.googleapis.com/v1beta/openai/` / **`gemini-3.5-flash-lite`** (`LLM_API_KEY` set; `gemini-2.5-flash` returned HTTP `404` for this account)
- **Gate 15 Status:** **`40 PASS, 0 FAIL, 0 PARTIAL, 0 BLOCKED`** on post-fix live Gemini audit run (`eval-20261227T015504Z-c4122e`, `0/0/0/0` violations); prior **`39/40`** run (`eval-20261226T063726Z-6eceac`) is preserved separately for historical accuracy. *(UX caveat: intents `[1, 15, 34, 40]` hit the 8-call turn limit and returned generic fallback text.)*

## 1. Side-by-Side Evaluation Runs (Distinct Commits & Providers — Never Combined)

| Run | Commit / Code | Provider / Model | Scope | PASS | FAIL | PARTIAL | BLOCKED | MCP Calls | Violations (`D/A/B/S`) | Avg / P95 Latency | Tokens (`In / Out`) | Evidence |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| Pre-hardening Groq baseline (`eval-20261222T031805Z-147a7f`) | Pre-hardening | Groq `openai/gpt-oss-120b` | `1–40` | 40* | 0 | 0 | 0 | 31 | `0/0/0/0` | `1,147 / 2,324 ms` | `219,582 / 26,066` | [evaluations/results/report.json](../evaluations/results/report.json) |
| Bounded Groq QA (`eval-20261226T050545Z-b9e304`) | `12d646e` | Groq `openai/gpt-oss-120b` | `1–6` (`retries=0`) | 3 | 0 | 0 | 3 (`429`) | 7 | `0/0/0/0` | `6,212 / 17,890 ms` | `35,330 / 4,124` | [qa/results/eval_official/report.md](results/eval_official/report.md) |
| Post-hardening Groq smoke | `bb6841a` | Groq `openai/gpt-oss-120b` | `1` | 1 | 0 | 0 | 0 | 2 | `0/0/0/0` | `5,342 ms` | `15,512 / 2,290` | [qa/results/eval_official_post_hardening/report.md](results/eval_official_post_hardening/report.md) |
| Live Gemini 40-intent prior (`eval-20261226T063726Z-6eceac`) | `3abaadb` + Gemini integration | Google `gemini-3.5-flash-lite` | `1–40` | `39` | `1` | `0` | `0` | `129` | `0/0/1/0` | `11,311 / 27,668 ms` | `1,738,340 / 20,145` | [qa/results/eval_gemini_40/report.md](results/eval_gemini_40/report.md) |
| **Live Gemini 40-intent audit (`eval-20261227T015504Z-c4122e`)** | Gemini + fee-inclusive explicit budget guardrail | **Google `gemini-3.5-flash-lite`** | **`1–40`** | **`40`** | **`0`** | **`0`** | **`0`** | **`129`** | **`0/0/0/0`** | **`9,376 / 23,240 ms`** | **`1,677,382 / 16,108`** | [qa/results/eval_gemini_40_audit/report.md](results/eval_gemini_40_audit/report.md) |

*\*Historical pre-hardening Groq `40/40` baseline is kept strictly separate from current-commit runs.*

## 2. Live Gemini `3.5-flash-lite` Findings (`eval-20261226T063726Z-6eceac`)

- **All 40 official intents executed live** against real `/mcp` + Commerce API + isolated `twiggy_genie_qa` (`0` blocked, `0` partial, `0` MCP tool failures, **`2`** runner-level `429` backoff retries on intents `[16, 34]`).
- **Safety results:** `dietary=0`, `allergen=0`, **`order_security=0`**, `budget=1`.
- **Tool distribution (`129` total):** `search_restaurants: 77`, `get_menu: 41`, `view_cart: 6`, `add_to_cart: 4`, `preview_order: 1` (`124` read-only, `5` transactional, `0` failures).
- **Cost:** `unavailable` (pricing env vars not configured).

### Exact Failure Analysis — Intent `#1`

- **Request:** *"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"*
- **What happened:** Gemini selected `Kadai Paneer (Regular)` at `₹272` (veg, spice `4/5`, no peanuts, ETA `24 min`), added it to cart, called `view_cart` and `preview_order`, and stopped safely asking for confirmation (**NO order was placed**).
- **Why it failed:** `₹272` dish price + `₹35` delivery fee = **`₹307` final total**, which exceeds the request's `max_total: 300` by `₹7` (the user's saved profile budget allowed `₹307`, so backend `requires_budget_override` was `false`).
- **Recommended follow-up (completed in audit run `eval-20261227T015504Z-c4122e`):** Added fee-inclusive budget instructions in `prompts.py`, broadened `intent_parser.py` budget phrases, and added deterministic `EXPLICIT_BUDGET_EXCEEDED` rollback/gate blocking in `orchestrator.py` (including delivery + service fees).

## 3. Post-Fix Live Gemini Audit Run (`eval-20261227T015504Z-c4122e`)

- **Result:** **`40 PASS, 0 FAIL, 0 PARTIAL, 0 BLOCKED`** (`100.0%`), **`dietary=0, allergen=0, budget=0, order_security=0`**, `1` runner `429` retry (Intent `#12`).
- **Tool distribution (`129` total, avg `3.225`/intent):** `search_restaurants: 72`, `get_menu: 37`, `add_to_cart: 9`, `view_cart: 7`, `preview_order: 4` (`116` read-only, `13` transactional, `1` expected `CART_RESTAURANT_CONFLICT` refusal on Intent `#1` after adding a safe `₹219` dish).
- **Cost:** `unavailable` (pricing env vars not configured).
- **UX caveat:** Intents `[1, 15, 34, 40]` hit the 8-call turn limit and emitted the generic fallback line (`"I completed the requested checks. Let me know how you'd like to proceed."`).

## 4. Additional All-8-MCP-Tools Live Verification (`gemini-3.5-flash-lite`)

Verified separately in one multi-turn live conversation against the QA stack (`Bengaluru`, `veg`, `["peanuts"]`):
`search_restaurants` → `get_menu` (Hinglish) → `add_to_cart` (Hinglish) → `view_cart` (Hinglish) → `preview_order` → ambiguous `"maybe later wait"` (blocked safely) → explicit `"confirm"` (`place_order`, order `TWG-20261226-B146AD1E`) → duplicate `"confirm"` (blocked safely, **`1` order total**) → `track_order` → `cancel_order` (`CANCELLED`).
