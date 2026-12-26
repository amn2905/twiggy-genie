# Twiggy Genie — Two-Way Voice, STT/TTS & Hinglish QA Report

- **Evaluated Commit:** `d83f049` (`main` / `origin/main`)
- **Automated Probe Data:** [qa/results/voice_results.json](results/voice_results.json)
- **Physical Hardware Gate Status:** **`PENDING MANUAL HARDWARE EXECUTION`** *(never mark passed using headless Chromium results)*

## 1. Verified Automated Checks (Non-Hardware)

- `web/src/lib/voice/voice.test.ts` (**9/9 PASS**, `vitest v4.1.12`): filler cleanup, `"rupees 300"` → `"₹300"`, strict preservation of negation/quantities/allergens, index-keyed deduplication (zero duplicate concatenation / interim never overwrites final), `WebSpeechAdapter` lifecycle (`onstart`/`onresult`/`onerror`/`onend`, unfinalized stop fallback, `not-allowed`, cancel, no infinite restart), `SpeechController` ordered sentence queue + deduplication + pause/resume/interrupt/replay + autoplay error surfacing, missing Hindi voice warning, and ID/JSON/table TTS sanitization.
- `web/src/features/genie/GenieChatUI.test.tsx` (**3/3 PASS**): GFM table rendering (`remark-gfm`), XSS/HTML/script blocking, streaming incomplete-table stabilizer, `DishDetailCard` conservative allergen wording (`"No allergens listed by the restaurant."` / `"Allergen information unavailable."` — never `"allergen-free"`), disabled unavailable dish Add button, `VoiceModeToggle`, `VoiceRecordingBar` (`Heard originally:` edit comparison), and `GenieSpeakingBar` interruption controls.
- `web/src/features/genie/ToolExecutionTrace.test.tsx` (**1/1 PASS**): collapsed by default with friendly labels; expands cleanly to show technical details.
- `genie-agent/tests/test_response_builder_and_stt.py` (**3/3 PASS**): structured dish/menu/preview/text responses, zero internal IDs or table pipes in `speech_text`, conservative allergen wording, preview never claims order placed, optional server STT proxy enforces auth + `consent: true` + `503` when unconfigured + MIME validation (`415`) + zero key leakage.
- `genie-agent/tests/test_nlu_voice_multilingual.py` (**3/3 PASS**): English/Hindi/Hinglish detection, switching, semantic confirmation gate fail-closed on `stt_confidence < 0.70` and `stt_confidence=None`.
- Live two-way voice SSE probe on QA stack (`d83f049`): `/health` `stt_configured: false`, STT gates `401/400/503`, spoken bare `"yes"` blocked, English voice `"Show me vegetarian restaurants."` (`Bengaluru`) returned `8` cards & clean `speech_text` in `1,222 ms` with persisted `message_metadata`.

## 2. Manual Physical Hardware Acceptance Matrix (Required Before Release)

Execute on real devices with physical microphones and speakers over `http://localhost:5173` (or HTTPS staging); record actual browser/OS versions and results.

| Device / Browser | Scenario | Expected Behavior | Status |
| --- | --- | --- | --- |
| Desktop Chrome (`__`) | Mic permission grant & deny | Indicator shows listening on grant; clear error on deny; zero crash | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Flow 1 — English two-way (*"Show me vegetarian restaurants."*) | Editable transcript; restaurant cards render; Genie automatically speaks concise summary (no IDs/pipes) | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Flow 2 — Hinglish menu (*"Mujhe Chaat Hub ka menu dikhao."*) | Editable Hinglish transcript (`"Heard originally:"` if edited); menu cards appear; speaks using best available voice | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Flow 3 — Dish selection (*"Ek masala dosa add kar do."*) | Authorized cart update + cart card + spoken confirmation (no auto-order) | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Flow 4 — Interrupt Genie while speaking | Speech stops immediately, queue clears, mic opens cleanly without feedback loop | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Flow 5 — Text Mode silent | Typed request renders cards + text; **no** automatic speech plays | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Background noise, autoplay block, pause/resume/stop/replay | Controls work; blocked autoplay surfaces Replay hint; low/missing confidence fails closed | PENDING MANUAL HARDWARE |
| Desktop Edge (`__`) | English, Hindi (`hi-IN`), Hinglish STT + TTS voices | Missing Hindi voice warns honestly and falls back cleanly | PENDING MANUAL HARDWARE |
| Android Chrome (`__`) | Mobile mic capture, silence pause, cancel, interruption | Single utterance cleanly ended; zero background recording after exit | PENDING MANUAL HARDWARE |
| iOS Safari (`__`) | SpeechRecognition / fallback & TTS voice picker | Graceful text fallback if unsupported; zero unhandled error | PENDING MANUAL HARDWARE |
| Unsupported browser (e.g., Firefox) | Mic button & optional server STT notice | Honest unsupported notice; text input unaffected | PENDING MANUAL HARDWARE |
