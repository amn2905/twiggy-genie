# Database Code & Migration Verification Report

- **Audit date:** `2026-12-27`
- **Scope:** SQLAlchemy models, Alembic migrations (`0001`–`0005`, `g001`), constraints, indexes, pooling, transaction boundaries, and isolated disposable migration rehearsal (no dev or prod DB mutations).
- **Status:** **PASS**

## 1. Current Revision Separation

| Database | Current Revision | Target Release Revision | Notes |
| --- | --- | --- | --- |
| **Local dev (`twiggy_genie`)** | `0003_group_orders_and_language` | `0005_order_events` / `g001_genie_initial` | Verified untouched (`120` restaurants, `3000` dishes, `1` user, `1` order) |
| **Isolated QA (`twiggy_genie_qa`)** | `0005_order_events` / `g001_genie_initial` | `0005_order_events` / `g001_genie_initial` | Active target for all G4/G4.2/final automated suites |

## 2. Rehearsal & Integrity Evidence (Reused from G6 Live Run, `2026-12-27`)

Zero SQLAlchemy model or migration files changed since the G6 rehearsal (`database_migration_report.md`, `qa/results/g4_3/database_migration_readiness.md`):

- **Fresh empty DB (`twiggy_g6_fresh_drill`):** `commerce-api` `0001→0005_order_events` + `genie-agent` `→ g001_genie_initial` (`24` tables) — **PASS**.
- **Existing DB (`twiggy_g6_existing_drill`):** `0005 → downgrade 0003 → upgrade head` (`0005_order_events`) — **PASS**.
- **Backup & restore (`pg_dump -Fc`, `231K`):** Restored cleanly (`120` restaurants, `3000` dishes, `0` orphans, `pub=0005_order_events`, `genie=g001_genie_initial`) — **PASS**.
- **Constraints & indexes:** `fk=4 | ck=28 | idx=13` on `user_preferences` & `order_events` (PG 18 includes `NOT NULL` internal checks in `information_schema.CHECK`) — **PASS**.
- **Transaction & concurrency design:** Argon2id user+profile created atomically; confirmation consumption atomic (`201`+`409` on concurrent double-place); simulator uses `SELECT ... FOR UPDATE SKIP LOCKED`; SSE closes pooled session before streaming loop.
- **Destructive-downgrade warning:** Downgrading past `0004`/`0005` drops `user_preferences`, `preference_learning_enabled`, and `order_events`. Prefer application-image rollback.

**Limitations:** Owner must capture a verified backup/PITR and execute `alembic upgrade head` on target staging/production databases (`docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`).
