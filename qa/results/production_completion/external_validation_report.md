# External Validation Consolidated Report

- **Updated:** `2026-12-27` (base commit `d9db22f`)
- **Status:** **`BLOCKED` / `NOT EXECUTED`** *(no blocked or unexecuted test is reported as `PASS`).*

| External Gate | Status | Evidence / Exact Blocker | Unblock Requirement |
| --- | :---: | --- | --- |
| **Live LLM Smoke (`test_llm_live.py`)** | **BLOCKED** | Re-executed live inside `twiggy-qa-genie-agent` (`task-4178`, `LLM_CONFIGURED_ENV_LEN 53`): Gemini returned HTTP **`429`** on retries and failed closed cleanly with `LLM_RATE_LIMITED` (`7.20s`) | Paid/refreshed TPM quota |
| **Live LLM — Official Intent #40** | **BLOCKED** | Same quota constraint; historical plan at `qa/results/g4_3/live_llm_acceptance_plan.md` | Run `python -m evaluations.run_eval --start-id 40 --end-id 40 --retries 2 --retry-wait 65` once quota is available |
| **Live LLM — Journey D (EN & Hinglish)** | **BLOCKED** | Same quota constraint; classifier tests `16/16 PASS` | Execute live Journey D Playwright spec on isolated QA/staging |
| **Physical Voice & TTS (4 platforms)** | **BLOCKED** | Automated unit/NLU/STT checks **PASS** (`voice.test.ts` `9/9`, `test_nlu_voice_multilingual.py`); no physical mic/speaker hardware | Complete `V-01..V-12` checklist in `qa/results/g4_3/voice_acceptance_plan.md` |
| **Cursor Desktop MCP Client** | **NOT EXECUTED** | `Cursor.exe` absent on audit workstation. Official MCP SDK & live Streamable HTTP E2E (`5/5`, `8/8` tools) **PASS** | Verify on a host with Cursor installed (`qa/results/g4_3/cursor_mcp_verification.md`) |
| **Third-Party Staging Penetration Test** | **NOT EXECUTED** | Scope ready (`qa/results/g4_3/pentest_scope.md`); unauthorized testing prohibited | Written authorization + staging environment window |
