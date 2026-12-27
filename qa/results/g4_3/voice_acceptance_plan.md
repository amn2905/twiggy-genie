# Twiggy Genie — G4.3 Physical Voice & TTS Acceptance Plan

- **Current gate status:** **`BLOCKED`** *(physical microphone, speaker, and mobile/desktop OS audio hardware unavailable in automated session).*
- **Application-side automated verification:** **`PASS`** (`web/src/lib/voice/voice.test.ts` `9/9`, `genie-agent/tests/test_nlu_voice_multilingual.py`, `test_response_builder_and_stt.py`, `GenieChatUI.test.tsx`).

## 1. Inspected Application-Side Implementation (`web/src/lib/voice/stt.ts`, `tts.ts`, `GeniePage.tsx`)

| Capability | Verified Code Behavior | Automated Status |
| --- | --- | :---: |
| Speech input & recognition | `Web Speech API` (`SpeechRecognition` / `webkitSpeechRecognition`) with index-keyed `finalByIndex` map preventing duplicate concatenation and protecting finalized segments from interim overwrites; handles `onstart`, `onspeechstart`, `onspeechend`, `onresult`, `onerror`, `onend` | **PASS** *(unit)* |
| Hinglish & multilingual | `en-IN`, `hi-IN`, `hinglish`, `auto` language preference; backend script/marker detection & conversation persistence | **PASS** *(unit)* |
| Text-to-speech output | `SpeechSynthesis` queue preferring `hi-IN` / `en-IN` voices, strips Markdown code fences & pipe tables before speaking, surfaces honest warnings when matching OS voices are absent, supports pause/resume/stop/replay/interrupt | **PASS** *(unit)* |
| Low-confidence fail-closed | STT confidence `< 0.70` or missing fails closed to `AMBIGUOUS` requiring user review (never auto-sends or auto-orders) | **PASS** *(unit)* |
| Server STT proxy (optional) | Disabled unless `GENIE_STT_API_KEY` set (currently unset in `.env` and `stt_configured: false` in QA `genie-agent`); consent-gated; raw audio not persisted | **PASS** *(unit & config)* |
| Permission / mic / network / cancel | `VoiceRecordingBar` surfaces errors, unfinalized transcripts (`isFinalized=false`), cancel, retry, and never restarts infinitely | **PASS** *(unit)* |

## 2. Repeatable Physical Device Acceptance Checklist (Execute on Target Hardware)

Test matrix: **Desktop Chrome**, **Desktop Edge**, **Android Chrome**, **iOS Safari** *(note: Web Speech API availability varies; unsupported browsers must degrade gracefully to text)*.

| ID | Test Case | Procedure | Expected Result | Chrome (Win/Mac) | Edge | Android Chrome | iOS Safari |
| --- | --- | --- | --- | :---: | :---: | :---: | :---: |
| V-01 | Mic permission prompt & grant | Open `/genie`, tap mic, click **Allow** | Clear recording indicator, live interim text appears | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-02 | Mic permission denial | Block mic in site settings, tap mic | Clear actionable permission-denied error; app remains usable by typing; no infinite retry | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-03 | Microphone unavailable | Disable/unplug mic device, tap mic | Graceful error message; no crash or hang | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-04 | English speech recognition | Speak `"Find spicy vegetarian food under 300 rupees"` | Accurate transcript placed in composer for review; **does not auto-submit** | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-05 | Hindi speech recognition (`hi-IN`) | Select Hindi, speak food query | Accurate Devanagari transcript without duplicate segments | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-06 | Hinglish handling (`auto` / Hinglish) | Speak `"Yaar kuch teekha veg khaana suggest karo"` | Meaningful transcript preserved without silently rewriting intent; edit works cleanly | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-07 | User cancellation & silence timeout | Start recording, tap Cancel; repeat staying silent | Mic indicator clears, audio tracks released, unfinalized text flagged if present | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-08 | Network interruption mid-speech | Toggle Airplane mode/offline while recording | Recognition stops gracefully with network error; no loop | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-09 | TTS auto-speak (Voice mode) | Enable Voice mode, send query, listen to reply | Speaks clean prose (no Markdown pipes/JSON), handles browser autoplay policy honestly | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-10 | TTS Pause / Resume / Stop / Replay / Interrupt | Trigger controls while Genie is speaking; tap mic to interrupt | Playback pauses/resumes/stops immediately; tapping mic stops TTS before recording | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-11 | Missing `hi-IN` / `en-IN` voice fallback | Test device lacking Hindi voice | Warning banner displayed; full text remains readable; no false claim that Hindi audio played | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| V-12 | Background noise & confirmation safety | Speak in noisy room; verify ordering flow | Low-confidence transcripts ask for confirmation; voice input alone never bypasses order preview/confirm | `[ ]` | `[ ]` | `[ ]` | `[ ]` |

Record date, tester, OS/browser versions, pass/fail notes, and audio observations before marking this gate `PASS`. **Do not claim PASS from headless browser runs.**
