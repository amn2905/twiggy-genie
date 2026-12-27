# Twiggy Genie — G4.2.1 Browser Validation Report

- **Executed:** `2026-12-27T07:03:04.292Z`
- **Spec:** `web/e2e/g4_2_validation.spec.ts` (zero LLM API calls)
- **Target:** `http://127.0.0.1:5175` (rebuilt `twiggy-genie-qa-qa-web:latest`, digest `sha256:fb5441016262a7cb99a57537a1bc93d993e9a755ae226e096fc8a6d4695d6cb4`)
- **Result:** **`16/16 PASS` (`0 FAIL`, `22.3s`)**
- **Raw results:** `qa/results/g4_2_1/browser/results.json`
- **Screenshots:** `qa/results/g4_2_1/browser/genie_1280x720.png`, `qa/results/g4_2_1/browser/genie_mobile_390x844.png`, `qa/results/g4_2_1/browser/profile_mobile_toast_390x844.png`
- **Previous G4.2 evidence preserved untouched:** `qa/results/g4_2/browser/`

## Run Comparison (Initial G4.2.1 Diagnostic Run vs Final Verified Run)

1. **Initial G4.2.1 diagnostic run (`14/16 PASS, 2 FAIL`):** Caught two **real** defects — (a) mobile `<AppHeader>` toast overlap (`toastTop=68.00` vs `headerBottom=120.50`, covering all 6 mobile nav tabs on `/profile`), and (b) logout `401` race (`GET /api/cart`, `GET /api/genie/suggestions?limit=4`, `GET /api/genie/conversations` refetched after `authApi.logout()` revoked the cookie).
2. **Final G4.2.1 run after code fixes (`16/16 PASS, 0 FAIL`):** Every check passed with **zero** `401` responses and only **1** expected intentional `409 Conflict` (`POST /api/checkout/place-order` replay security probe).

## Complete Check Table

| Check | Status | Detail |
| --- | :---: | --- |
| `register_and_onboard` | **PASS** | `http://127.0.0.1:5175/genie` |
| `sonner_toast_desktop_clears_header` | **PASS** | `toastTop=72.00, headerBottom=56.00, overlappingControls=none` |
| `viewport_1280x720` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_1366x768` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_1440x900` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_mobile_390x844` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `mobile_composer_placeholder_unclipped` | **PASS** | `placeholder="Ask Genie in English, Hindi, or Hinglish..."`, `clientHeight=62, scrollHeight=62, renderedHeight=64, renderedWidth=254` |
| `sonner_toast_mobile_clears_header` | **PASS** | `toastTop=128.00, headerBottom=120.50, overlappingControls=none` |
| `login_and_profile_persist` | **PASS** | Address & budget persisted across reload |
| `discovery_filters_and_menu` | **PASS** | `cards=12`, `R001` menu visible |
| `cart_checkout_replay_and_nginx_sse_proxy` | **PASS** | `addStatus:201, replayStatus:409, proxySseStatus:200, hasPlaced:true` |
| `order_detail_live_sse_reconnect_terminal` | **PASS** | `sse_urls=2` (offline drop → reconnect → `Completed`) |
| `no_token_in_sse_url` | **PASS** | `count=2` |
| `no_direct_db_or_mcp` | **PASS** | Zero requests to `:5434`, `:5432`, `:8201/mcp` |
| `zero_page_errors` | **PASS** | `0` uncaught errors |
| `zero_console_errors` | **PASS** | `expected_http_console=1, unexpected=0` (`POST /api/checkout/place-order` `409`) |

## Visual Screenshot Inspection

- **`genie_1280x720.png`:** Desktop header, language selector, `Live Cart`, weather suggestions, and single-line composer are clean; settled toast rests at `72px` cleanly below the `56px` header.
- **`profile_mobile_toast_390x844.png`:** All 6 mobile `<AppHeader>` navigation items (`Genie`, `Restaurants`, `Groups`, `Orders`, `Profile`, `Settings`) are fully uncovered and unobstructed; settled toast sits cleanly at `128px` below the `120.5px` header border.
- **`genie_mobile_390x844.png`:** Mobile composer placeholder renders cleanly on 2 unclipped lines (`clientHeight=62, scrollHeight=62`). Minor non-blocking visual trade-off of the global `mobileOffset={{ top: 128 }}`: on `GeniePage` (whose mobile header is `56px`), a transient toast briefly overlaps the non-interactive `"Hey, G4.2.1! I'm Genie."` greeting text rather than any interactive header/nav control.
