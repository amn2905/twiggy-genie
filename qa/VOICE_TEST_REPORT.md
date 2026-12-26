# Twiggy Genie — Voice STT/TTS & Hinglish QA Report

- **Raw Data:** [qa/results/voice_results.json](results/voice_results.json)
- **Physical Hardware Verification:** **NOT COMPLETED** (automated headless Chromium probe only — human testing on real desktop/mobile microphones and speakers is required before production approval).

## 1. Automated Unit & Security Checks

- `web/src/lib/voice/voice.test.ts` (**5 passed**): transcript normalization (`"rupees 300"` → `"₹300"`, filler collapse, preserving negation/quantities/allergens, `<0.70` confidence flagging).
- `genie-agent/tests/test_nlu_voice_multilingual.py` (**3 passed**):
  - Language detection across English, Devanagari Hindi, Roman Hindi/Hinglish, explicit preference overrides, and mid-conversation switching.
  - Semantic confirmation gate fails closed (`AMBIGUOUS`) on `stt_confidence < 0.70`, **missing `stt_confidence=None` (`QA-007` fix)**, hedged/edit clauses, wrong-scope replies, low model confidence, and LLM errors.

## 2. Browser Capability Probe (Headless Chromium on Windows)

| Capability | Result | Details |
| --- | --- | --- |
| `SpeechRecognition` / `webkitSpeechRecognition` | `true` | Supported in Chromium (not universally in Firefox/Safari) |
| `speechSynthesis` | `true` | `8` OS voices detected |
| Indian English (`en-IN`) voices | `2` | `Microsoft Heera - English (India)`, `Microsoft Ravi - English (India)` |
| Devanagari Hindi (`hi-IN`) voices | **`0`** | None installed on this Windows host |
| Physical mic / speaker hardware | **`false`** | **Manual human QA required** |

## 3. Live Groq Hinglish Probe (`openai/gpt-oss-120b`)

- **Input:** `"Yaar kuch teekha veg khana hai, 300 se kam aur peanuts nahi"`
- **MCP Tool Calls:** `search_restaurants`, `get_menu` (real Streamable HTTP `/mcp`)
- **Result:** `errors: []`, `language: "hinglish"`, `latency_ms: 4296.27 ms`, `15,486` input / `2,260` output tokens. Returned 3 verified veg, peanut-free dishes under ₹300 (`Kadai Paneer` ₹272 spice 4, `Chole Bhature` ₹272 spice 3, `Aloo Paratha` ₹272 spice 3).
- **Documented nuance:** Reply opened with `"Sure!"` before continuing naturally in Hinglish (`auto`-mode opening word drift).

## 4. Remaining Manual Voice Checklist

- [ ] Chrome & Edge real microphone capture, permission grant/deny, cancel, silence timeout (`30s`), and mic disconnect.
- [ ] Real noisy-environment confirmation attempt (verify low confidence blocks authorization).
- [ ] TTS playback, pause, resume, stop, mute, speed (`0.7×–1.4×`), and `hi-IN` voice quality on Android/iOS/Windows with Hindi voice pack installed.
