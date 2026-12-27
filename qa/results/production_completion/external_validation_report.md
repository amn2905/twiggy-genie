# External Validation Consolidated Report

Detailed plans/checklists (not repeated here):
- Live LLM: [`qa/results/g4_3/live_llm_acceptance_plan.md`](../g4_3/live_llm_acceptance_plan.md)
- Physical Voice & TTS: [`qa/results/g4_3/voice_acceptance_plan.md`](../g4_3/voice_acceptance_plan.md)
- Cursor Desktop MCP: [`qa/results/g4_3/cursor_mcp_verification.md`](../g4_3/cursor_mcp_verification.md)

| External Gate | Status | Evidence / Exact Blocker | Unblock Requirement |
| --- | :---: | --- | --- |
| **Live LLM — Official Intent #40** | **BLOCKED** | Zero calls executed to avoid HTTP `429` / unauthorized paid spend; config verified (`openai_compatible` / `gemini-3.5-flash-lite`, key set `LEN=53`). Historical: Pre-G2/Post-G2 `40/40`, Post-G3 `39/40` | Approved paid/refreshed TPM quota, then run `python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65` |
| **Live LLM — Journey D (EN & Hinglish)** | **BLOCKED** | Same quota constraint; deterministic classifier tests `16/16 PASS` | Execute live Journey D Playwright flow against isolated QA/staging |
| **Physical Voice & TTS (4 platforms)** | **BLOCKED** | Automated unit/NLU/STT tests **PASS** (`voice.test.ts` `9/9`, `test_nlu_voice_multilingual.py`); no physical mic/speaker hardware available | Human execution of `V-01..V-12` on Chrome, Edge, Android Chrome & iOS Safari |
| **Cursor Desktop MCP Client** | **NOT EXECUTED** | `Cursor.exe` not installed (`~/.cursor` exists without executable). Official Python MCP SDK & Inspector (`2025-11-25`, `8/8` tools) already **PASS** | Run documented `.cursor/mcp.json` check on a host with Cursor installed |

No blocked or unexecuted external check is counted as `PASS`.
