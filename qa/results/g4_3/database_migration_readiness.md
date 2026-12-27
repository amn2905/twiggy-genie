# Twiggy Genie — G4.3 Database Migration Readiness Review

- **Review date:** `2026-12-27`
- **Migrations inspected verbatim:** `commerce-api/migrations/versions/0004_preference_memory.py` and `0005_order_events.py`
- **Dev DB status (`twiggy_genie`):** **UNTOUCHED** at `120 | 3000 | 1 | 1 | 0003_group_orders_and_language` (live-verified in G4.3).
- **Production / dev migrations executed in G4.3:** **None.**

## 1. Migration Dependency Chain & Schema Changes

| Revision | `down_revision` | Operations | Constraints / Indexes / FKs |
| --- | --- | --- | --- |
| `0004_preference_memory` | `0003_group_orders_and_language` | `ADD COLUMN user_profiles.preference_learning_enabled BOOLEAN NOT NULL DEFAULT true`; `CREATE TABLE user_preferences` | PK `id` (UUID); FK `user_id -> users.id ON DELETE CASCADE`; unique `(user_id, category, normalized_key)`; 4 `CHECK` constraints (`category`, `source`, `confidence 0..1`, `evidence_count >= 0`); 4 indexes |
| `0005_order_events` | `0004_preference_memory` | `CREATE TABLE order_events` | PK `sequence` (`BIGINT` autoincrement); unique `event_id` & nullable `history_id`; FKs `order_id/user_id ON DELETE CASCADE`, `history_id ON DELETE SET NULL`; 4 `CHECK` constraints (`event_type`, `previous_status`, `status`, `actor`); 4 indexes (`event_id`, `occurred_at`, `(order_id, sequence)`, `(user_id, sequence)`) |

Genie Agent schema (`genie.alembic_version_genie`): remains at `g001_genie_initial` (no pending migration).

## 2. Upgrade, Locking, Downtime & Data Preservation Analysis

- **Upgrade path:** Strictly additive (`0003 → 0004 → 0005`). Existing rows in `users`, `user_profiles`, `restaurants`, `dishes`, `carts`, `orders`, and `order_status_history` are **preserved intact**.
- **PostgreSQL 18.6 locking behavior:**
  - `0004`: `ADD COLUMN ... NOT NULL DEFAULT true` uses a **metadata-only fast default** on PostgreSQL 11+ (no table rewrite!), requiring a brief `ACCESS EXCLUSIVE` lock on `user_profiles`. `CREATE TABLE user_preferences` touches only the new table.
  - `0005`: `CREATE TABLE order_events` creates a brand-new table and indexes — **zero locks** on existing `orders` or `order_status_history` except brief `SHARE ROW EXCLUSIVE` for FK creation (`orders`, `users`, `order_status_history`).
- **Expected downtime:** Near-zero / sub-second DDL inside a brief maintenance window with `lock_timeout` configured (e.g., `SET lock_timeout = '5s'`) so migrations fail fast rather than queuing behind long transactions.
- **Downgrade safety:** **DESTRUCTIVE.**
  - `0005` `downgrade()` drops `order_events` (permanently destroys replayable SSE history).
  - `0004` `downgrade()` drops `user_preferences` and `user_profiles.preference_learning_enabled` (permanently destroys all saved/learned preference memory).
  - **Preferred rollback:** Roll back **application images only** and leave additive `0004`/`0005` schema objects in place (compatible with prior `0003` code).
- **Verified QA drill evidence (`docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`):** `upgrade head → downgrade 0003 → upgrade head` (`PASS`) + `pg_dump -Fc` (`217K`) + restore drill (`120` restaurants, `3000` dishes, `0` orphans, `0005_order_events`, `g001_genie_initial` — `PASS`).

## 3. Production Migration Execution Checklist

1. `[ ]` Confirm written owner approval for target DB & maintenance window.
2. `[ ]` Verify exact target DB identity (`SELECT current_database(), inet_server_addr();`).
3. `[ ]` Capture `pg_dump "$TARGET_DATABASE_URL" -Fc --no-owner --no-acl` + managed Postgres PITR snapshot/branch; record SHA-256 checksum.
4. `[ ]` Test-restore backup into temporary isolated DB (`restaurants=120`, `dishes=3000`, `orphan_dishes=0`, current Alembic revisions match).
5. `[ ]` Run `python -m alembic current` (expect `0003_group_orders_and_language`).
6. `[ ]` Execute `python -m alembic upgrade head` with `lock_timeout` enabled.
7. `[ ]` Run `python -m alembic current` (expect `0005_order_events (head)`).
8. `[ ]` Confirm row counts on `restaurants`, `dishes`, `users`, `orders` match pre-migration snapshot exactly; inspect `\d+ public.user_preferences` & `\d+ public.order_events`.
9. `[ ]` Deploy updated `commerce-api` and `web`, verify `/health`, `/api/health/database`, `/api/preferences`, and SSE `PLACED` emission with a disposable test user.
10. `[ ]` Monitor logs, error rates, and DB connections for 15 minutes; clean up disposable smoke user.
11. `[ ]` Only execute `alembic downgrade` with **separate explicit approval** and a fresh verified backup.
