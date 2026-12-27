# Twiggy Genie — G4.2.2 Frontend Regression Report

- **Date:** `2026-12-27`
- **Source changes in G4.2.2:** None (`web/src/` unchanged since G4.2.1; only `web/Dockerfile` runtime stage updated)
- **Backend changes in G4.2.2:** None (backend regression suites were not re-run; G4.2 baselines remain valid)

| Check | Command | Result | Details |
| --- | --- | :---: | --- |
| TypeScript check | `tsc --noEmit` | **PASS** | Exit `0`, zero errors |
| Unit / component tests | `npm run test -- --run` (Vitest `v4.1.12`) | **PASS** | **`9/9` test files, `30/30` tests passed** (`31.10s`) |
| Production build | `tsc -b && vite build` (Vite `v6.4.6`) | **PASS** | `2518` modules transformed, built in **`11.42s`** |
| Bundle asset delivery | `curl -sSI http://127.0.0.1:5175/assets/AppHeader-C7vOpwOr.js` | **PASS** | `HTTP/1.1 200 OK`, `application/javascript`, `2578` bytes |
| Frontend bundle secret scan | `grep` scan of `/usr/share/nginx/html/assets/` | **PASS** | `CLEAN_FRONTEND_BUNDLE` (`0` hits) |
