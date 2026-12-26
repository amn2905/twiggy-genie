# Twiggy Genie — Two-Way Voice, STT/TTS & Hinglish QA Report

- **Automated Probe Data:** [qa/results/voice_results.json](results/voice_results.json)
- **Physical Hardware Gate Status:** **`PENDING MANUAL HARDWARE EXECUTION`** *(do NOT mark passed using headless Chromium results)*

## 1. Verified Automated Checks (Non-Hardware)

- `web/src/lib/voice/voice.test.ts` (**9/9 PASS** on `vitest v4.1.12`): filler cleanup, `"rupees 300"` → `"₹300"`, strict preservation of negation/quantities/allergens, index-keyed deduplication (zero duplicate concatenation / interim never overwrites final), `WebSpeechAdapter` lifecycle (`onstart`/`onresult`/`onerror`/`onend`, unfinalized stop fallback, `not-allowed`, cancel, no infinite restart), `SpeechController` ordered sentence queue + deduplication + pause/resume/interrupt/replay + autoplay error surfacing, missing Hindi voice warning, and ID/JSON/table TTS sanitization.
- `web/src/features/genie/GenieChatUI.test.tsx` (**3/3 PASS**): GFM table rendering (`remark-gfm`), XSS/HTML/script blocking, streaming incomplete-table stabilizer, `DishDetailCard` conservative allergen wording (`"No allergens listed by the restaurant."` / `"Allergen information unavailable."` — never `"allergen-free"`), disabled unavailable dish Add button, `VoiceModeToggle`, `VoiceRecordingBar` (`Heard originally:` edit comparison), and `GenieSpeakingBar` interruption controls.
- `web/src/features/genie/ToolExecutionTrace.test.tsx` (**1/1 PASS**): collapsed by default with friendly labels; expands cleanly to show technical details.
- `genie-agent/tests/test_response_builder_and_stt.py` (**3/3 PASS**): structured dish/menu/preview/text responses, zero internal IDs or table pipes in `speech_text`, conservative allergen wording, preview never claims order placed, optional server STT proxy enforces auth + `consent: true` + `503` when unconfigured + MIME validation (`415`) + zero key leakage.
- `genie-agent/tests/test_nlu_voice_multilingual.py` (**3/3 PASS**): English/Hindi/Hinglish detection, switching, semantic confirmation gate fail-closed on `stt_confidence < 0.70` and `stt_confidence=None`.

## 2. Manual Two-Way Voice Acceptance Flows

Execute on real devices with physical microphones and speakers over `http://localhost:5173` (or HTTPS staging) and replace `PENDING` with actual browser/OS version and result.

| Flow / Scenario | Steps | Expected Behavior | Status |
| --- | --- | --- | --- |
| Flow 1 — English two-way | Switch to **Voice**, tap Mic, say *"Show me vegetarian restaurants."* → review transcript → Send | Transcript editable; restaurant cards render; Genie automatically speaks concise summary (no IDs/pipes) | PENDING MANUAL HARDWARE |
| Flow 2 — Hinglish menu | Select **Hinglish**, say *"Mujhe Chaat Hub ka menu dikhao."* → review/edit → Send | Editable Hinglish transcript (shows `"Heard originally:"` if edited); menu cards appear; speaks using best available voice with honest warning if Hindi voice absent | PENDING MANUAL HARDWARE |
| Flow 3 — Dish selection | Say *"Ek masala dosa add kar do."* → Send | Authorized MCP cart update executes; cart summary card displays; Genie speaks confirmed cart update without placing order | PENDING MANUAL HARDWARE |
| Flow 4 — Interrupt Genie | While Genie is speaking, tap **Speak** or **Mic** | Current speech stops immediately, pending queue clears, microphone starts cleanly without feedback loop | PENDING MANUAL HARDWARE |
| Flow 5 — Text Mode silent | Switch to **Text**, type a message, Send | Structured cards + response appear; **no** automatic speech plays unless user clicks **Listen** | PENDING MANUAL HARDWARE |
| Permission & errors | Deny mic permission / disconnect mid-speech / test Firefox | Clear alert banner, no crash, text chat remains usable | PENDING MANUAL HARDWARE |
| Optional server STT | Configure `GENIE_STT_API_KEY` server-side, enable consent checkbox in Voice Settings | Single utterance transcribes server-side over HTTPS; zero audio stored; disabling consent blocks upload | PENDING MANUAL HARDWARE |
| Safety gate check | At order preview, say vague/noisy *"uh yes maybe"* | Backend fails closed to `AMBIGUOUS`; order is **never** placed from speech confidence alone | PENDING MANUAL HARDWARE |

## 3. Earlier Browser Capability Probe (Automated Reference)

- Windows headless Chromium: `SpeechRecognition: true`, `speechSynthesis: true`, `8` voices (`Microsoft Heera - English (India)`, `Microsoft Ravi - English (India)`), **`0` `hi-IN` Devanagari Hindi voices installed**.
