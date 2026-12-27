# Twiggy Genie — G2 Preference Memory

Twiggy Genie includes a persistent, user-isolated preference memory system (`user_preferences` + `user_profiles.preference_learning_enabled` in PostgreSQL `public` schema, owned exclusively by `commerce-api`). It replaces the earlier `NullPreferenceMemory` no-op placeholder with `CommerceApiPreferenceMemory` inside `genie-agent`.

> **Architectural boundary:** Neither `genie-agent` nor `mcp-server` queries PostgreSQL `public.orders` or `public.user_preferences` directly. All storage, order-history analysis, updates, and deletions flow through authenticated JWT-only `commerce-api` `/api/preferences` endpoints.

## 1. Preference Categories & Sources

- **Categories:** `preferred_cuisine`, `frequent_dish`, `preferred_restaurant`, `typical_spending`, `preferred_portion`, `preferred_spice`, `preferred_time`, `explicit_preference`, `disliked_item`, `avoided_restaurant`.
- **Sources:**
  - `explicit` — directly provided or corrected by the user (in chat or Settings). Never expires (`expires_at = NULL`) and is never overwritten by order-history sync.
  - `order_history` — recurring patterns derived deterministically from completed (`DELIVERED`) orders (`>= 2` orders required). Expires after 90 days unless reinforced.
  - `inferred` — aggregate behavioral patterns (typical spending range, dominant spice bucket, ordering time window, explicit portion labels) derived from `>= 2` completed orders. Expires after 90 days unless reinforced.

## 2. Deterministic Learning Rules

- Strictly analyzes completed (`status = 'DELIVERED'`) orders (bounded lookback: latest `100` orders).
- **`CANCELLED` and in-progress orders are never treated as positive evidence.**
- One isolated completed order does not produce strong learned preferences (`MIN_RECURRING_EVIDENCE = 2`).
- Distinct dishes are counted once per order so one large multi-quantity order cannot skew memory.
- Portion sizes are inferred only when dish names explicitly include `(Regular)`, `(Large)`, `(Small)`, `(Half)`, `(Full)`, `(Family)`, or `(Mini)`.
- No sensitive personal characteristics are inferred.
- Unique constraint `(user_id, category, normalized_key)` prevents duplicates on repeated syncs; singleton categories (`preferred_spice`, `typical_spending`, `preferred_portion`, `preferred_time`) use stable keys so explicit edits always override inferred values.
- If `preference_learning_enabled = false`, syncing creates no new learned records.

## 3. Mandatory Precedence & Safety Rules

1. Backend-enforced dietary (`veg`, `nonveg`, `jain`, `eggetarian`) and allergen restrictions (incl. conservative `NULL` allergen rejection).
2. Current explicit user instruction in the active turn.
3. Explicitly saved user preferences (`source = 'explicit'`).
4. Order-history / inferred preferences (`source = 'order_history' | 'inferred'`).
5. General recommendation ranking.

Preference memory **never** overrides dietary/allergen checks, saved default budgets, high-value (`> ₹2,000`) approvals, or transactional order-confirmation gates. All stored values are sanitized (`<`, `>`, backticks, and control chars stripped) and framed inside `<untrusted_preference_data>` XML delimiters in prompts.

## 4. API Reference (`commerce-api`, JWT-only; MCP tokens return `403`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/preferences` | List active user-owned preferences (`?include_inactive=true`, `?category=...`, `?limit=50`) |
| `POST` | `/api/preferences` | Create or upsert an explicit preference |
| `PATCH` | `/api/preferences/{preference_id}` | Update value / `is_active` and promote source to `explicit` |
| `DELETE` | `/api/preferences/{preference_id}` | Delete a single user-owned preference |
| `DELETE` | `/api/preferences?scope=learned\|all` | Clear learned (or all) preferences for the authenticated user |
| `POST` | `/api/preferences/sync` | Run idempotent `DELIVERED`-order preference analysis |
| `PATCH` | `/api/preferences/settings` | Toggle `{"learning_enabled": true \| false}` |

## 5. Natural-Language Controls in Genie

- Save: `"I usually prefer South Indian food."`, `"I like moderately spicy food."`, `"I prefer meals under ₹300."`
- Correct / avoid: `"I no longer prefer Chinese food."`, `"I don't want to order from this restaurant again."`
- Forget: `"Forget my previous restaurant preferences."`, `"Forget my saved food preferences."`, `"Forget my learned food preferences."`
- Safety exclusions: Phrases touching allergies, diets, or safety overrides never route to preference memory.
- Confirmations are emitted only after `commerce-api` reports HTTP `2xx`. If `commerce-api` is unreachable, preference retrieval degrades gracefully to empty context and never blocks ordering.

## 6. Migration

```powershell
# Apply on target database (never run destructive resets on dev/prod)
docker compose exec commerce-api python -m alembic upgrade head
# Current head: 0005_order_events (includes 0004_preference_memory)
```

## 7. Evaluation

Run the 12-scenario evaluation suite against an isolated QA stack:

```powershell
python evaluations/run_preferences_eval.py
```

Outputs reproducible JSON and Markdown reports under `qa/results/preference_memory_eval/`.
