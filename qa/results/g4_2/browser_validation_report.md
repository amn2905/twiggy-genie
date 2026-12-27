# Twiggy Genie — G4.2 Phase 7: Browser Validation Report

- **Executed:** `2026-12-27T06:49:27.564Z`
- **Spec:** `web/e2e/g4_2_validation.spec.ts` (zero LLM API calls)
- **Target:** `http://127.0.0.1:5175` (unprivileged Nginx `1.28-alpine` reverse-proxying `/api/` and `/api/genie/`)
- **Raw results:** `qa/results/g4_2/browser/results.json`
- **Screenshots:** `qa/results/g4_2/browser/genie_1280x720.png`, `qa/results/g4_2/browser/genie_mobile_390x844.png`
- **Disposable test account:** `g42-e2e-1798354143469@example.com` (cleaned during final teardown)

## Strict Automated Check Summary

**Strict score:** `12 PASS / 2 FAIL / 14 total` (`0` `pageerror`s, `0` unexpected JS console errors).

| Step | Status | Detail | Assessment |
| --- | :---: | --- | --- |
| `register_and_onboard` | **PASS** | `http://127.0.0.1:5175/genie` | Auth & onboarding redirect working |
| `sonner_toast_clears_header` | **FAIL** *(timing)* | `toastTop=49.036537170410156, headerBottom=56` | Measured immediately upon route arrival mid-CSS slide-in; settled screenshots `200ms` later confirm toast rests cleanly below the `56px` header on desktop & mobile |
| `viewport_1280x720` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` | Clean layout, no header/cart overlap |
| `viewport_1366x768` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` | Clean layout |
| `viewport_1440x900` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` | Clean layout |
| `viewport_mobile_390x844` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` | No overflow or control overlap (minor placeholder clip noted below) |
| `login_and_profile_persist` | **PASS** | Address & budget persisted across reload | Cookie + CSRF auth flow working |
| `discovery_filters_and_menu` | **PASS** | `cards=12`, `R001` menu visible | Rating/open filters & menu fetch working |
| `cart_checkout_replay_and_nginx_sse_proxy` | **PASS** | `addStatus:201, replayStatus:409, proxySseStatus:200, hasPlaced:true` | Replay blocked; Nginx streams SSE unbuffered |
| `order_detail_live_sse_reconnect_terminal` | **PASS** | `sse_urls=2` | Offline drop → reconnect → terminal `Completed` |
| `no_token_in_sse_url` | **PASS** | `count=2` | Zero JWT/token query params |
| `no_direct_db_or_mcp` | **PASS** | empty | Zero browser requests to `:5434`, `:5432`, `:8201/mcp` |
| `zero_page_errors` | **PASS** | empty | Zero uncaught runtime errors |
| `zero_console_errors` | **FAIL** *(expected HTTP)* | `401 (Unauthorized)` ×2, `409 (Conflict)` ×1 | Chromium logs expected intentional HTTP statuses (post-logout/unauth session check `401` + intentional confirmation-replay probe `409`); `0` unexpected JS errors |

## Visual Screenshot Inspection

- **`genie_1280x720.png`:** Sidebar, `Genie Assistant` header, `Text`/`Voice` toggle, `Auto` language dropdown, `Live Cart` right pane, suggestion chips, and bottom composer are crisp and unclipped. The green toast (`"Preferences saved. Ready to order with Genie!"`) sits visibly **below** the `56px` header border line without covering `Auto` or `Live Cart`.
- **`genie_mobile_390x844.png`:** Header controls (`Genie A...`, mode toggle, `Auto`, `Cart (0)`) fit cleanly within `390px` with zero horizontal overflow. The green toast sits cleanly **below** the header bar. **Minor cosmetic observation (Low, non-blocking):** the bottom composer placeholder text wraps onto a second line whose bottom edge clips slightly inside the input height at `390px`.

## Live-LLM Browser Flows (Not Run in G4.2)

- Journey D (English & Hinglish live Genie chat in browser) remains **BLOCKED** due to Gemini HTTP `429` quota conservation (see `qa/results/g4_2/live_llm_report.md`). No mocked LLM output was substituted.
