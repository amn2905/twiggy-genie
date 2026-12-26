# Twiggy Genie — Accessibility & Responsive QA Report

- **Tool:** Playwright Chromium (`web/e2e/qa_comprehensive.spec.ts`) against rebuilt `twiggy-qa-web` (`http://localhost:5175`).
- **Raw Data:** [qa/results/accessibility_results.json](results/accessibility_results.json), [qa/results/frontend_results.json](results/frontend_results.json).

## 1. Automated DOM Accessibility Checks (`11 / 11` Routes Clean)

Checks evaluated: `<html lang>`, document `<title>`, single visible `<h1>`, form `<label>` / `aria-label` associations, accessible button names, and `prefers-reduced-motion: reduce`.

- **Initial finding (`QA-017`):** `/login` and `/register` used `<CardTitle>` (`<h3>`) instead of `<h1>`.
- **Fix verified:** Converted both page headings to semantic `<h1>`, rebuilt `qa-web`, and re-ran Playwright → **`routesWithIssues: []`** across `/`, `/login`, `/register`, `/genie`, `/restaurants`, `/restaurants/R001`, `/groups`, `/groups/create`, `/orders`, `/profile`, `/settings`.

## 2. Responsive Overflow Checks (`35 / 35` Clean)

Tested `1440×900`, `1280×800`, `768×1024`, `390×844`, and `360×800` across `/`, `/login`, `/genie`, `/restaurants`, `/groups`, `/orders`, `/profile`.

- **Initial finding (`QA-016`):** `158 px` horizontal overflow at `768×1024` on `/restaurants`, `/groups`, `/orders`, and `/profile` due to `AppHeader` switching to horizontal nav at `md:` (`768px`).
- **Fix verified:** Switched `AppHeader` nav breakpoint from `md:` to `lg:` (`1024px`). Re-run recorded **`0 px` horizontal overflow across all `35 / 35` route × viewport checks**.

## 3. Manual Checks Still Recommended

- Screen-reader walkthrough (NVDA / VoiceOver) for live SSE status announcements, `OrderPreviewCard` approval flow, and group order updates.
- Automated WCAG 2.1 AA contrast check (`axe-core`) on muted orange/gray badges and warning pills.
