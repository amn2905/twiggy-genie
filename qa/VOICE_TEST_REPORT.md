# Twiggy Genie — Voice STT/TTS & Hinglish QA Report

- **Automated Probe Data:** [qa/results/voice_results.json](results/voice_results.json)
- **Physical Hardware Gate Status:** **`PENDING MANUAL HARDWARE EXECUTION`** *(do NOT mark passed using headless Chromium results)*

## 1. Verified Automated Checks (Non-Hardware)

- `web/src/lib/voice/voice.test.ts` (**5/5 PASS** on `vitest v4.1.12`): filler cleanup, `"rupees 300"` → `"₹300"`, strict preservation of negation/quantities/allergens, `<0.70` confidence flagging.
- `genie-agent/tests/test_nlu_voice_multilingual.py` (**3/3 PASS**): English/Hindi/Hinglish detection, switching, semantic confirmation gate fail-closed on `stt_confidence < 0.70`, **missing `stt_confidence=None` (`QA-007`)**, hedged/edit replies, wrong-scope approvals, and LLM failures.
- **Headless Chromium Capability Probe (Windows host):** `SpeechRecognition: true`, `speechSynthesis: true`, `8` voices (`Microsoft Heera - English (India)`, `Microsoft Ravi - English (India)`), **`0` `hi-IN` Devanagari Hindi voices installed**.
- **Live Groq Hinglish Probe (`openai/gpt-oss-120b`):** `"Yaar kuch teekha veg khana hai, 300 se kam aur peanuts nahi"` → `search_restaurants` + `get_menu`, `errors: []`, `language: "hinglish"`, `4,296.27 ms`, `15,486` in / `2,260` out tokens; returned 3 veg peanut-free dishes under ₹300 (opened with `"Sure!"`).

## 2. Manual Physical Hardware Acceptance Matrix

Execute on real devices with physical microphones and speakers; replace `PENDING` with actual outcome, browser version, OS version, and notes.

| Device / Browser | Scenario | Expected Behavior | Status |
| --- | --- | --- | --- |
| Desktop Chrome (`__`) | Mic permission grant & deny | Indicator shows listening on grant; clear message on deny; zero crash | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | English (`en-IN`) ordering + edit before send | Transcript populates input; user edits text before submitting | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Hindi (`hi-IN`), Roman Hindi, Hinglish, mixed | Semantic constraints (veg/peanuts/budget) survive accurately | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | Background noise & incorrect recognition | Low/missing confidence forces clarification; never authorizes order | PENDING MANUAL HARDWARE |
| Desktop Chrome (`__`) | TTS play, pause, resume, stop, mute, auto-read | Controls work smoothly; auto-read stays off until opted in | PENDING MANUAL HARDWARE |
| Desktop Edge (`__`) | Push-to-talk STT + TTS + `en-IN`/`hi-IN` voices | Matches Chrome; unavailable Hindi voice falls back gracefully | PENDING MANUAL HARDWARE |
| Android Chrome (`__`) | Mobile mic capture, stop, `30s` timeout, cancel | Single utterance only; no background recording after exit | PENDING MANUAL HARDWARE |
| Android Chrome (`__`) | Mixed Hinglish speech + spoken confirmation gate | Ambiguous/noisy speech never triggers `place_order` | PENDING MANUAL HARDWARE |
| iOS Safari (`__`) | SpeechRecognition / fallback & TTS voice picker | Graceful text fallback if unsupported; no unhandled error | PENDING MANUAL HARDWARE |
| Unsupported browser (e.g., Firefox) | Mic button state & optional `VITE_STT_ENDPOINT` | Honest unsupported notice; text input unaffected | PENDING MANUAL HARDWARE |
| Any device | Mic disconnect mid-capture | Error banner + clean reset to idle state | PENDING MANUAL HARDWARE |
