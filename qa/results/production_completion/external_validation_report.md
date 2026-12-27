# External Validation Consolidated Report

- **Updated:** `2026-12-27`
- **Status:** **`BLOCKED` / `NOT EXECUTED`** *(no blocked or unexecuted test is counted as `PASS`).*

| External Gate | Status | Evidence / Exact Blocker | Unblock Requirement |
| --- | :---: | --- | --- |
| **Live LLM Smoke (`test_llm_live.py`)** | **BLOCKED** | Executed live inside `task-3933`: Gemini `gemini-3.5-flash-lite` returned **HTTP `429`** (`attempt 1 & 2`, failed closed cleanly with rate-limit message) | Paid/refreshed TPM quota |
| **Live LLM — Official Intent #40** | **BLOCKED** | Same quota constraint; historical Pre-G2/Post-G2 `40/40`, Post-G3 `39/40` (`qa/results/g4_3/live_llm_acceptance_plan.md`) | Run `python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65` once quota is available |
| **Live LLM — Journey D (EN & Hinglish)** | **BLOCKED** | Same quota constraint; classifier tests `16/16 PASS` | Execute live Journey D Playwright spec on isolated QA/staging |
| **Physical Voice & TTS (4 platforms)** | **BLOCKED** | Automated unit/NLU/STT checks **PASS** (`voice.test.ts` `9/9`, `test_nlu_voice_multilingual.py`); no physical mic/speaker hardware | Complete `V-01..V-12` checklist in `qa/results/g4_3/voice_acceptance_plan.md` |
| **Cursor Desktop MCP Client** | **NOT EXECUTED** | `Cursor.exe` absent (`~/.cursor` exists without executable). Official MCP SDK & Inspector (`2025-11-25`, `8/8` tools) **PASS** | Run documented check on a host with Cursor installed (`qa/results/g4_3/cursor_mcp_verification.md`) |
| **Third-Party Staging Penetration Test** | **NOT EXECUTED** | Scope ready (`qa/results/g4_3/pentest_scope.md`); unauthorized testing prohibited | Written authorization + staging environment window |
