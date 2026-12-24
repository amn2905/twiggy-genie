# Twiggy Genie — Advanced Conversational AI Features

This document describes natural-language understanding, voice ordering (STT/TTS), Hindi/Hinglish multilingual support, collaborative group food ordering, and contextual time-and-weather recommendations.

## 1. Unrestricted Natural-Language Understanding & Multilingual Support

- **Architecture:** `genie-agent/app/agent/language.py`, `context.py`, `prompts.py`, `confirmation_gate.py`, and `orchestrator.py`.
- **No fixed command dictionary:** Ordinary requests in English, Hindi (Devanagari), Roman Hindi, Hinglish, colloquialisms, indirect expressions, or minor ASR typos are interpreted semantically by the configured LLM (`openai/gpt-oss-120b` on Groq by default).
- **Language Detection & Persistence:**
  - `preferred_language` (`auto`, `en`, `hi`, `hinglish`) is persisted on `user_profiles` (`0003_group_orders_and_language`) and updated via `PATCH /api/profile` without resetting the active conversation.
  - In `auto` mode, `detect_message_language()` checks Devanagari script density and Roman-Hindi discourse markers to mirror the user's latest message naturally while preserving restaurant/dish names and `₹` prices.
- **Conversation Reference Context:**
  - `conversation.context_json` tracks concise entity references (`last_restaurants`, `last_menu`, `last_cart_items`, `last_added_dish`, `last_order_id`, `last_detected_language`) so follow-ups like `"open the second one"`, `"add that dosa"`, `"make it three"`, or `"remove the previous item"` resolve cleanly across turns without bloating prompt tokens.
- **Deterministic Confirmation Gate (Semantic + Zero-Trust):**
  - Natural confirmations (`"Haan, order kar do"`, `"Theek hai, confirm"`, `"That's fine, proceed"`, `"Haan, yehi final hai"`) are classified by a tiny zero-tool structured LLM call (`classify_semantic_gate_reply`), then **strictly validated by deterministic backend invariants**:
    1. Valid active preview bound to the authenticated user & active conversation.
    2. Unexpired confirmation; live cart fingerprint re-verified by `commerce-api`.
    3. Independent budget override and `> ₹2,000` high-value approvals match the exact active gate state.
    4. `confidence >= 0.85`, `has_condition_or_edit == false`, and cross-state scope mismatch rejected.
    5. Voice confirmations with `stt_confidence < 0.70` are deterministically forced to `AMBIGUOUS` with the visual amount displayed.
    6. Bare `"yes"`/`"haan"` without an active preview never places an order.
    7. LLM errors/malformed JSON fail closed to `AMBIGUOUS`.

## 2. Voice Ordering (STT & TTS)

- **Modules:** `web/src/lib/voice/normalize.ts`, `stt.ts`, `tts.ts`, and `web/src/features/genie/VoiceControls.tsx`.
- **Push-to-talk STT:**
  - Primary adapter: free native browser **Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition`).
  - Optional fallback adapter: `ServerSttAdapter` posts recorded audio **only** when `VITE_STT_ENDPOINT` is explicitly configured (disabled by default — no paid APIs introduced).
  - Never continuously records without explicit user action; raw audio is never persisted.
  - Safety timeout stops capture after 30 seconds; handles denied mic permissions, missing mic, network errors, cancel, and retry cleanly.
  - **Safe transcript normalization:** collapses stuttered filler words (`"um um"`) and normalizes spoken rupees (`"rupees 300"` → `"₹300"`) while strictly preserving negation, quantities, allergens, diets, and dish/restaurant names. Flags low confidence (`< 0.70`) and `[inaudible]` tokens for review.
- **Browser TTS:**
  - Uses `window.speechSynthesis` / `SpeechSynthesisUtterance` with voice selection, speed (`0.7×–1.4×`), listen, pause, resume, stop, mute, and opt-in auto-read (off by default for shared-device privacy).
  - Strips markdown tables, pipes, and converts `₹` to `"rupees "` before speaking.
  - Gracefully notes that Hinglish pronunciation depends on OS/browser-installed Indian/Hindi voices.

## 3. Collaborative Group Food Ordering

- **Tables (`0003_group_orders_and_language`):** `group_orders`, `group_order_members`, `group_order_items`, `group_order_invites`.
- **Existing MCP tools preserved:** All 8 required `/mcp` tools remain unchanged. Group operations run on dedicated, independently authorized `/api/groups/*` endpoints:
  - `POST /api/groups`, `GET /api/groups`, `GET /api/groups/{ref}`
  - `POST /api/groups/{ref}/invite-preview` (POST body keeps invite tokens out of URL/access logs)
  - `POST /api/groups/{ref}/invite`, `DELETE /api/groups/{ref}/invite/{invite_id}`
  - `POST /api/groups/{ref}/join` (authenticated member or guest)
  - `DELETE /api/groups/{ref}/members/{member_id}`
  - `POST /api/groups/{ref}/items`, `PATCH /api/groups/{ref}/items/{item_id}`, `DELETE /api/groups/{ref}/items/{item_id}`
  - `POST /api/groups/{ref}/lock`, `POST /api/groups/{ref}/cancel`
  - `POST /api/groups/{ref}/checkout/preview`, `approve-budget-override`, `approve-high-value`, `confirm`
  - `GET /api/groups/{ref}/events` (SSE live cart notifications with fetch-header auth + polling fallback)
- **Invitation & Member Security:**
  - Raw invite links travel strictly in URL **hash fragments** (`/group/:publicId/join#invite=tg_inv_...`) so tokens are never sent in HTTP requests, Referer headers, or server logs.
  - Raw invite tokens (`tg_inv_...`) and guest member tokens (`tg_grp_...`) are returned **once** and stored strictly as **SHA-256 digests**. Both prefixes are scrubbed from backend logs.
  - Invites enforce expiration, revocation, `usage_limit` (row-locked `FOR UPDATE`), and `participant_limit`.
  - Guests receive **only scoped group permissions** via `X-Group-Member-Token` (`sessionStorage`); they cannot access host accounts, other groups, or mutate another member's items.
- **Independent Guardrails & Consolidated Checkout:**
  - Every dish added by any participant is checked against **that participant's** own `diet` and `allergens` (including conservative `NULL` allergen rejection), single-restaurant constraint, open restaurant status, and dish availability.
  - Locking freezes participation and item edits. Checkout preview revalidates every member's item, computes authoritative totals, checks `min(host.default_budget, group_budget_limit)` and the independent `> ₹2,000` high-value gate, and issues a single-use `OrderConfirmation` (`cart_id=NULL`).
  - Final confirmation re-verifies fingerprint, prices, guardrails, and both independent approvals inside one transaction to create **one consolidated** `orders` row.

## 4. Contextual Time & Weather Recommendations

- **Weather Provider:** [Open-Meteo Weather Forecast API](https://open-meteo.com/) (free non-commercial tier: no API key, 600 calls/min, 5,000/hr, 10,000/day, **CC BY 4.0 attribution required**).
  - Commercial deployments must upgrade to a paid Open-Meteo tier or self-host (AGPLv3).
  - Uses verified `DATASET_CITY_CENTROIDS` (mean coordinates of real dataset restaurants) or explicit user coords — never fabricates coordinates for unknown cities.
  - Configurable via `WEATHER_ENABLED`, `WEATHER_PROVIDER`, `OPEN_METEO_BASE_URL`, `WEATHER_TIMEOUT_SECONDS`, and `WEATHER_CACHE_TTL_SECONDS` (default `900s`).
  - Returns honest `source` values (`open_meteo_live`, `open_meteo_cache`, `stale_cache`, `unavailable`), `is_stale`, and `observed_at`; never labels stale/missing observations as live.
- **Time-of-Day Intelligence:**
  - Uses city timezone (`Asia/Kolkata` for all 6 dataset cities) to classify `breakfast`, `lunch`, `evening_snacks`, `dinner`, and `late_night`.
- **Safety & Soft Ranking:**
  - Served via `GET /api/suggestions` (Commerce API) and proxied at `GET /api/genie/suggestions` (Genie Agent).
  - Queries only real open restaurants and available dishes passing hard dietary, allergen, unknown-metadata, and budget guardrails. Time and weather act strictly as soft ranking signals and never auto-add items to carts.

## 5. Known Limitations

- **Browser Voice APIs:** `SpeechRecognition` is supported primarily in Chromium-based browsers (Chrome/Edge) and requires HTTPS or `localhost`. Firefox/Safari may fall back to text input or an optional self-hosted `VITE_STT_ENDPOINT`.
- **Hinglish TTS Pronunciation:** Quality depends on the user's installed OS/browser voices.
- **Groq Free-Tier Limits:** Back-to-back multi-tool turns can trigger `8,000 TPM` / `100 RPD` HTTP `429` limits; fail-fast `Retry-After` handling surfaces clear user alerts without leaking secrets or retrying transactions.
- **Group Payment Splitting:** Not implemented (no external payment processor is integrated); the organizer places one consolidated order.
- **Weather Coverage:** Cities outside `DATASET_CITY_CENTROIDS` without user-supplied coordinates report `source: "unavailable"` honestly.
