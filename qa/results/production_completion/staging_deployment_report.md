# Phase G7 — Controlled Staging Deployment Report

- **Status:** **`BLOCKED`** *(explicit staging infrastructure, private container registry, domain/TLS, secrets, and user approval have not been provided).*
- **Strict honesty rule:** Local isolated QA (`twiggy-qa-*`) is **not** counted as staging deployment acceptance.

## Pre-Conditions Required to Unblock G7

1. Owner approves staging provider, private/access-controlled URLs, TLS certificates, managed staging Postgres (`sslmode=require`), and managed staging Redis (`rediss://`).
2. Push all 4 release images to a private registry, record **registry manifest digests**, rebuild `web` with staging `VITE_*` URLs, and re-run Trivy against the pushed registry digests.
3. Configure staging secret manager with distinct non-default secrets, `APP_ENV=production` (or strict validator mode), `ORDER_SIM_ENABLED=false`, and `WEATHER_ENABLED=false`.
4. Take verified staging DB backup & run approved migrations `0004`/`0005` (`database_migration_report.md`).
5. Execute the 21-item staging acceptance suite (signup/login, profile/prefs, search/menu, diet/allergen, cart/preview/confirm/place/track/cancel, group ordering, voice, Hinglish, preference memory, SSE, isolation, rate limits, errors, headers, mobile) plus authorized staging pentest (`security_and_pentest_report.md`).
6. Confirm rollback to previous immutable digest works cleanly.
