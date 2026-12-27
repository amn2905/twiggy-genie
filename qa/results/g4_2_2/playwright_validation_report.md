# Twiggy Genie — G4.2.2 Playwright Validation Report

- **Executed:** `2026-12-27` against rebuilt `qa-web` (`nginx 1.28.3-r12`, digest `sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5`)
- **Spec:** `web/e2e/g4_2_validation.spec.ts` (zero LLM API calls)
- **Result:** **`16/16 PASS` (`0 FAIL`, `22.2s`)**
- **Raw JSON & screenshots:** `qa/results/g4_2_2/browser/`

| Check | Status | Detail |
| --- | :---: | --- |
| `register_and_onboard` | **PASS** | `http://127.0.0.1:5175/genie` |
| `sonner_toast_desktop_clears_header` | **PASS** | `toastTop=72.00, headerBottom=56.00, overlappingControls=none` |
| `viewport_1280x720` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_1366x768` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_1440x900` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `viewport_mobile_390x844` | **PASS** | `{"overflow":0,"clips":false,"overlaps":false}` |
| `mobile_composer_placeholder_unclipped` | **PASS** | `clientHeight=62, scrollHeight=62, renderedHeight=64, renderedWidth=254` |
| `sonner_toast_mobile_clears_header` | **PASS** | `toastTop=128.00, headerBottom=120.50, overlappingControls=none` |
| `login_and_profile_persist` | **PASS** | Cookie + CSRF auth flow persisted across reload |
| `discovery_filters_and_menu` | **PASS** | `cards=12`, `R001` menu rendered |
| `cart_checkout_replay_and_nginx_sse_proxy` | **PASS** | `addStatus:201, replayStatus:409, proxySseStatus:200, hasPlaced:true` |
| `order_detail_live_sse_reconnect_terminal` | **PASS** | `sse_urls=2` (offline drop → reconnect → `Completed`) |
| `no_token_in_sse_url` | **PASS** | `count=2` (zero JWT/token query params) |
| `no_direct_db_or_mcp` | **PASS** | Zero direct calls to `:5434`, `:5432`, `:8201/mcp` |
| `zero_page_errors` | **PASS** | `0` uncaught errors |
| `zero_console_errors` | **PASS** | `expected_http_console=1` (`POST /api/checkout/place-order` `409`), `0` `401`s, `0` unexpected |
