# Phase G6 — Database Migration & Rehearsal Report

Detailed review & execution checklist: [`qa/results/g4_3/database_migration_readiness.md`](../g4_3/database_migration_readiness.md) and [`docs/G4_2_DATABASE_RELEASE_RUNBOOK.md`](../../../docs/G4_2_DATABASE_RELEASE_RUNBOOK.md).

## 1. Live Disposable Rehearsal Results (`2026-12-27`, `twiggy-qa-postgres`, `PostgreSQL 18.6`)

| Drill Step | Target Disposable DB | Exact Verified Outcome | Status |
| --- | --- | --- | :---: |
| Fresh empty DB upgrade (`commerce-api`) | `twiggy_g6_fresh_drill` | `0001_initial_schema` → `0002` → `0003` → `0004_preference_memory` → `0005_order_events` | **PASS** |
| Fresh empty DB upgrade (`genie-agent`) | `twiggy_g6_fresh_drill` | `→ g001_genie_initial`; **`pub=0005_order_events \| genie=g001_genie_initial \| tables=24`** | **PASS** |
| Existing DB downgrade & re-upgrade | `twiggy_g6_existing_drill` *(cloned from `twiggy_genie_qa`)* | `0005_order_events` → `downgrade 0003_group_orders_and_language` → `upgrade head` → **`0005_order_events (head)`** | **PASS** |
| Backup (`pg_dump -Fc`) | `twiggy_g6_existing_drill` | `/tmp/g6_drill.dump` (`231K`, custom format, `--no-owner --no-acl`) | **PASS** |
| Restore (`pg_restore`) + integrity check | `twiggy_g6_restore_drill` | **`rest=120 \| dishes=3000 \| orphans=0 \| pub=0005_order_events \| genie=g001_genie_initial \| prefs_tbl=user_preferences \| events_tbl=order_events`** | **PASS** |
| Constraints & indexes check | `twiggy_g6_existing_drill` | **`fk=4 \| ck=28 \| idx=13`** *(PG 18 counts `NOT NULL` checks inside `information_schema.CHECK`)* | **PASS** |
| Disposable cleanup | All 3 drill DBs + `/tmp/g6_drill.dump` | Dropped cleanly; `twiggy-qa-postgres` stopped | **PASS** |
| Dev DB isolation check | `twiggy_genie` | **`120 \| 3000 \| 1 \| 1 \| 0003_group_orders_and_language`** (untouched) | **PASS** |

- **Application smoke test against `0005_order_events`:** Already verified on `twiggy_genie_qa` (`54/54` API, `12/12` G2, `12/12` G3, `16/16` Playwright PASS; zero schema changes since).
- **Downgrade warning:** Downgrading past `0004`/`0005` **permanently destroys** `user_preferences`, `preference_learning_enabled`, and `order_events`. Prefer application-image rollback while keeping additive tables intact.
- **No migrations applied to dev or production databases.**
