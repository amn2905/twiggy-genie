# Twiggy Genie — G4.2.1 Final Defect Closure Report

- **Date:** `2026-12-27`
- **Base commit (HEAD / `origin/main`):** `fc16df9` (`docs: add final release-readiness assessment and validation reports`)
- **Final Release Classification:** **`NOT READY`** *(current `qa-web` image digest runs installed `nginx 1.28.2-r1` with `6 CRITICAL` + `13 HIGH` CVEs; all G4.2.1 application/test/hygiene defects are closed, and refreshing `web` to `nginx >= 1.28.3-r10` + green Trivy re-scan restores `CONDITIONALLY READY` status pending external gates.)*

## 1. Defect Closure Summary

| # | Objective / Defect | Root Cause | Fix Applied | Verification | Status |
| ---: | --- | --- | --- | --- | :---: |
| 1 | Playwright `zero_console_errors` classification | Intentional replay `409` and logout `401` responses logged by Chromium were not distinguished from real console errors; investigating strict failures also exposed a **real logout `401` race** | Updated `web/e2e/g4_2_validation.spec.ts` to strictly allow-list only intentional `401`/`409` URLs+phases while failing on any unexpected console or HTTP `>=400` error. Fixed real app race by adding `enabled: Boolean(user)` to `conversationsQuery`, `cartQuery` (`GeniePage.tsx`, `LiveCartPanel.tsx`), and `genie-suggestions` (`ContextualSuggestionsPanel.tsx`) plus `await qc.cancelQueries()` in `GeniePage.tsx` `handleLogout()` | `16/16 PASS` (`expected_http_console=1` — only the intentional `POST /api/checkout/place-order -> 409`, **`0` `401`s**, `0` unexpected) | **CLOSED** |
| 2 | Sonner notification animation test & mobile `<AppHeader>` overlap | E2E read `boundingBox()` mid-entry animation; running settled check on mobile `/profile` also exposed a **real overlap** (`toastTop=68` vs `AppHeader` 2-row height `120.50`, covering all 6 mobile nav items) | Added `waitForToastSettled()` + `checkToastAgainstHeader()` checking zero overlap against every visible interactive control in `<header>` on both desktop (`1280×720`) and mobile (`390×844`). Updated `<Toaster>` in `web/src/app/providers.tsx` to `offset={{ top: 72, right: 16 }}` and `mobileOffset={{ top: 128, left: 16, right: 16 }}` | Desktop `toastTop=72.00, headerBottom=56.00, overlappingControls=none`; Mobile `toastTop=128.00, headerBottom=120.50, overlappingControls=none` | **CLOSED** |
| 3 | Mobile composer placeholder clipping (`390×844`) | `Textarea` rendered at `min-h-[44px]` (`rows={1}`), clipping the wrapped 66-character placeholder vertically on `390px` viewports | Updated `web/src/features/genie/GeniePage.tsx` composer placeholder to `"Ask Genie in English, Hindi, or Hinglish..."` and class to `"min-h-[64px] max-h-32 resize-none leading-5 sm:min-h-[44px]"`; preserved `aria-label="Message Genie"`, keyboard submit, voice controls, and `44px` desktop height | `clientHeight=62, scrollHeight=62, renderedHeight=64, renderedWidth=254` + visual screenshot check (`genie_mobile_390x844.png`) | **CLOSED** |
| 4 | Git hygiene (`web/test-results/.last-run.json`) | Root `.gitignore` had no Playwright entries (`web/.gitignore` absent). File history: added in `2693eb2`, deleted in `2ce15b2`, re-added in `2ff9d3a`, updated in `9bc8b81` and `fc16df9` | Added `web/test-results/`, `web/playwright-report/`, `test-results/`, `playwright-report/`, and `blob-report/` to root `.gitignore`. Left Git index untouched (no `git rm --cached` / destructive commands) | Verified via `git log --stat -- web/test-results/.last-run.json` & `.gitignore` update. Owner action at next commit: `git rm --cached web/test-results/.last-run.json` | **CLOSED (future artifacts ignored; index untouched)** |
| 5 | Fresh Trivy container image security scan | `qa-web` layer cached `nginx 1.28.2-r1` (`alpine 3.23.3`) with `6 CRITICAL`, `13 HIGH`, `13 MEDIUM`, `1 LOW` CVEs (all fixed in `1.28.3-r10`). Backend Python images have `0` Alpine OS CVEs; `setuptools 70.3.0` alerts proven stale SBOM false positives (runtime `84.2.1` in all 3 containers) | **No images auto-upgraded** per G4.2.1 rules; full JSON evidence & severity breakdown saved in `qa/results/g4_2_1/trivy/` and `qa/results/g4_2_1/trivy_report.md` | Exact final image digests scanned with Trivy `v0.77.0` + fresh `trivy-db:2` | **OPEN BLOCKER (`qa-web` nginx upgrade required)** |

## 2. Regression Checks Run

- Frontend `tsc --noEmit`: **PASS**
- Vitest (`npm run test -- --run`): **PASS** (`9/9` files, `30/30` tests)
- Production build (`tsc -b && vite build`): **PASS** (`18.29s`)
- Playwright `e2e/g4_2_validation.spec.ts` (4 viewports + desktop/mobile toast + placeholder + checkout replay + Nginx SSE proxy + reconnect + strict console/HTTP check): **PASS** (`16/16`)
- Nginx `/healthz` headers: **PASS** (`HTTP/1.1 200 OK`, single `Content-Type: text/plain`, `nosniff`, `DENY`, `strict-origin-when-cross-origin`, `Permissions-Policy`, `CSP`)
- Built frontend bundle secret scan & `git diff` secret scan: **PASS** (`CLEAN_FRONTEND_BUNDLE`, `DIFF_SECRET_HITS=0`)
- Backend regression: Not re-run because **zero** backend files were modified in G4.2.1.

## 3. Files Modified / Created (Uncommitted)

- **Modified:** `.gitignore`, `web/src/app/providers.tsx`, `web/src/features/genie/GeniePage.tsx`, `web/src/features/genie/ContextualSuggestionsPanel.tsx`, `web/src/features/cart/LiveCartPanel.tsx`, `web/e2e/g4_2_validation.spec.ts`, `qa/results/g4_2/FINAL_RELEASE_READINESS.md`
- **Created:** `qa/results/g4_2_1/defect_closure_report.md`, `qa/results/g4_2_1/browser_validation_report.md`, `qa/results/g4_2_1/trivy_report.md`, `qa/results/g4_2_1/PROGRESS.md`, `qa/results/g4_2_1/browser/*`, `qa/results/g4_2_1/trivy/*`
- **No commits, pushes, deployments, or dev DB migrations performed.**
