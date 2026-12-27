# Twiggy Genie — G4.2 Database Release & Migration Runbook

> **Applies to:** Pending migrations `0004_preference_memory` and `0005_order_events` on PostgreSQL `18.6` (Docker local) or Neon PostgreSQL (`?sslmode=require`, production).  
> **Current status:** Applied and verified **only** on isolated QA/test databases (`twiggy_genie_qa`, `twiggy_genie_qa_test`). Development database (`twiggy_genie`) remains at **`0003_group_orders_and_language`**. **Do not execute on dev/prod without explicit approval.**

## 1. Migration Inventory

| Revision | Parent | Changes | Reversible? | Data-Loss Risk on Downgrade |
| --- | --- | --- | --- | --- |
| `0004_preference_memory` | `0003_group_orders_and_language` | Adds `public.user_preferences` table, indexes, checks, and `user_profiles.preference_learning_enabled` (`BOOLEAN NOT NULL DEFAULT true`) | Yes | **YES — destructive:** `downgrade` drops `user_preferences` and `preference_learning_enabled` (all saved/learned preference memory lost) |
| `0005_order_events` | `0004_preference_memory` | Adds `public.order_events` table (`BIGSERIAL sequence` PK, unique `event_id`, unique nullable FK `history_id`, `(order_id, sequence)` & `(user_id, sequence)` indexes, `CHECK` constraints) | Yes | **YES — destructive:** `downgrade` drops `order_events` (all replayable SSE event history lost) |

Genie Agent schema (`genie`, tracked independently in `genie.alembic_version_genie`) remains at `g001_genie_initial` (no pending G4.2 migration).

## 2. Pre-Migration Backup (Mandatory)

1. Confirm target database identity (`current_database()`, host, never mix dev/QA/prod).
2. Capture a consistent PostgreSQL custom-format dump (`-Fc`):
   ```bash
   pg_dump "$TARGET_DATABASE_URL" -Fc --no-owner --no-acl -f "twiggy_pre_0005_$(date -u +%Y%m%dT%H%M%SZ).dump"
   ```
3. On managed Neon/RDS PostgreSQL, also record a Point-in-Time Recovery (PITR) timestamp or create a pre-migration snapshot branch.
4. Store the dump encrypted off-host with SHA-256 checksum recorded.

## 3. Backup Verification (Before Touching Target)

Restore the dump into a temporary isolated database (e.g., `twiggy_restore_check`) and verify:

```sql
SELECT count(*) AS restaurants FROM public.restaurants;
SELECT count(*) AS dishes FROM public.dishes;
SELECT count(*) AS orphan_dishes
FROM public.dishes d LEFT JOIN public.restaurants r ON d.restaurant_id = r.id
WHERE r.id IS NULL;
SELECT version_num FROM public.alembic_version;
SELECT version_num FROM genie.alembic_version_genie;
```

Drop `twiggy_restore_check` once verified. Do not proceed if `pg_restore` fails or counts disagree.

## 4. Migration Execution

```bash
# Run from commerce-api runtime with target DATABASE_URL configured
python -m alembic current
python -m alembic upgrade head
python -m alembic current   # Must report: 0005_order_events (head)
```

Expected runtime: sub-second DDL on small tables (`0004` adds one table + one defaulted column; `0005` adds one new table with indexes). Schedule inside a brief maintenance window on production so `user_profiles` `ALTER TABLE` acquires its metadata lock cleanly.

## 5. Post-Migration Schema & Data Verification

```sql
SELECT (SELECT count(*) FROM public.restaurants) AS restaurants,
       (SELECT count(*) FROM public.dishes) AS dishes,
       (SELECT count(*) FROM public.users) AS users,
       (SELECT count(*) FROM public.orders) AS orders;
SELECT version_num FROM public.alembic_version;   -- expect 0005_order_events
\d+ public.user_preferences
\d+ public.order_events
```

Verify existing `restaurants`, `dishes`, `users`, and `orders` row counts match the pre-migration snapshot exactly.

## 6. Application Health Verification

1. Start/roll out `commerce-api` and `web` pointing at the migrated DB.
2. Verify `GET /health` (`200`), `GET /api/health/database` (`200`, `connected=true`), `mcp-server` `GET /ready` (`200`), `genie-agent` `GET /health/ready` (`200`), and `web` `GET /healthz` (`200`, `Content-Type: text/plain`).
3. Run a non-destructive smoke test with a disposable user:
   - `GET /api/preferences` returns `200`.
   - Placing a disposable order emits `PLACED` on `GET /api/orders/{id}/events` (`text/event-stream`).
4. Monitor error logs and DB connection count for 15 minutes.

## 7. Rollback Criteria & Destructive-Downgrade Warning

Trigger rollback only if:
- Migration fails mid-transaction (Alembic transactional DDL rolls back automatically on PostgreSQL).
- Post-migration health probes fail persistently or `5xx` error rate exceeds threshold.
- Critical schema/constraint regression breaks authentication, cart, checkout, or order reads.

> **WARNING:** Downgrading from `0005_order_events` to `0003_group_orders_and_language` **permanently drops** `public.order_events`, `public.user_preferences`, and `user_profiles.preference_learning_enabled`. Never run `alembic downgrade` on a database containing valuable preference or event history without first capturing a fresh backup.

## 8. Recovery Procedure

1. **Application-only issue (schema healthy):** Roll back application containers (`commerce-api` / `web`) to the prior release tag. Keep `0004`/`0005` schema in place — additive tables/columns remain compatible with prior `0003` code.
2. **Schema rollback explicitly required & approved:**
   ```bash
   python -m alembic downgrade 0003_group_orders_and_language
   ```
   Confirm `alembic current` reports `0003_group_orders_and_language` and verify prior release health checks.
3. **Full data recovery (corruption or unwanted data loss):** Restore the verified pre-migration `pg_dump -Fc` snapshot (or Neon PITR branch) into a new database, verify row counts and Alembic revisions, then swap `DATABASE_URL` / `GENIE_DATABASE_URL` after approval.

## 9. Verified QA Drill Evidence

- Executed on isolated `twiggy_genie_qa_mig_drill` (`upgrade head` → `downgrade 0003` → re-`upgrade head` → `0005_order_events`) — **PASS**.
- Executed `pg_dump -Fc` (`217K`) + `pg_restore` into `twiggy_genie_qa_restore_drill` → `120` restaurants, `3000` dishes, `0` orphan dishes, `pub_rev=0005_order_events`, `genie_rev=g001_genie_initial` — **PASS**.
- Development DB (`twiggy_genie`) remains untouched at `0003_group_orders_and_language`.
