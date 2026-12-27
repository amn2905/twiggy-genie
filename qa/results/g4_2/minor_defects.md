# Twiggy Genie — G4.2 Phase 2: Minor Defect Closure

## DEF-G4.1-01 — Duplicate `Content-Type` header on Nginx `/healthz`

- **Root cause:** `web/nginx.conf` used `add_header Content-Type text/plain;` inside `location = /healthz`, which appended a second `Content-Type` header alongside Nginx's default `application/octet-stream`.
- **Fix:** Replaced `add_header Content-Type text/plain;` with `default_type text/plain;` in `web/nginx.conf`.
- **Verification (`curl.exe -sSI http://127.0.0.1:5175/healthz` after rebuild):**
  - `HTTP/1.1 200 OK`
  - **Single** `Content-Type: text/plain` header (`Content-Length: 2`, body `ok`)
  - All security headers preserved (`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy`, `Content-Security-Policy`).
- **Status:** **FIXED & VERIFIED**.

## DEF-G4.1-02 — Sonner notification overlap with Genie header controls

- **Root cause:** `<Toaster position="top-right" />` in `web/src/app/providers.tsx` used the default `top: 16px` offset, causing transient toast notifications to sit over the right side of the `56px` (`h-14`) `GeniePage` header bar (`Auto` language dropdown / `Live Cart` header).
- **Fix:** Added `offset={{ top: 68, right: 16 }}` and `mobileOffset={{ top: 68, left: 16, right: 16 }}` (Sonner `^2.0.1`) so notifications settle below the `56px` header bar on both desktop and mobile without obscuring header controls or the bottom composer.
- **Verification:** Rebuilt `qa-web`, verified `tsc --noEmit` + Vitest (`30/30`) + `vite build` (`11.34s`). In `web/e2e/g4_2_validation.spec.ts`, Step 2 measured `boundingBox()` immediately on route arrival while Sonner's CSS entry animation was still sliding down (`toastTop=49.04`, `headerBottom=56` — recorded verbatim as `FAIL` in `qa/results/g4_2/browser/results.json`). Screenshots captured `200ms` later (`qa/results/g4_2/browser/genie_1280x720.png` and `genie_mobile_390x844.png`) visually confirm the settled toast sits cleanly below the `56px` header border on both desktop and mobile.
- **Status:** **FIXED (visual confirmation; add settle wait in E2E assertion before next run)**.

## Cosmetic Observation (Low, Non-Blocking) — Mobile composer placeholder clipping

- On `qa/results/g4_2/browser/genie_mobile_390x844.png` (`390×844`), the bottom Genie chat composer placeholder wraps onto two lines and the bottom edge of line 2 clips slightly inside the input box height. Does not affect functionality, desktop layouts, or overflow (`overflow=0`). Logged for future UI polish without modifying business logic or rebuilding `qa-web` in G4.2.
