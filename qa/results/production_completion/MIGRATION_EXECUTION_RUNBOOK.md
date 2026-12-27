# Twiggy Genie — Migration Execution Runbook (Owner-Operated)

> **Applies to:** PostgreSQL `18.6` / Neon PostgreSQL (`?sslmode=require`).  
> **Verified state (`2026-12-27`):** Development DB `twiggy_genie` remains untouched at `0003_group_orders_and_language` (`120` restaurants, `3000` dishes, `1` user, `1` order). Isolated QA DB `twiggy_genie_qa` runs at `0005_order_events` + `g001_genie_initial`. **Do not execute against production/dev without backup and explicit approval.**

## 1. Migration Inventory & Revision Chain

### `commerce-api` (`public.alembic_version`)
1. `0001_initial_schema` *(root)* — Initial 11 commerce tables.
2. `0002_phase2_auth_and_lifecycle` → `0001` — `revoked_tokens`, `dishes.is_available`, order lifecycle columns.
3. `0003_group_orders_and_language` → `0002` — `user_profiles.preferred_language`, group ordering tables.
4. `0004_preference_memory` → `0003` — `user_preferences` table + `user_profiles.preference_learning_enabled` (`DEFAULT true`).
5. `0005_order_events` → `0004` (`head`) — Durable `order_events` SSE replay log (`BIGSERIAL sequence`, unique `event_id`, unique nullable FK `history_id`, `(order_id, sequence)` & `(user_id, sequence)` indexes, `CHECK` constraints).

### `genie-agent` (`genie.alembic_version_genie`)
1. `g001_genie_initial` *(root, `head`)* — Dedicated `genie` schema (`conversations`, messages, traces, pending approvals).

## 2. Verified Rehearsal Evidence (`2026-12-27`, Disposable PG `18.6`)

Executed exclusively on disposable databases inside `twiggy-qa-postgres` (all 3 drill DBs dropped afterwards):
- **Fresh empty DB (`twiggy_closure_fresh_drill`):** `0001→0005_order_events` + `g001_genie_initial` → **`24` tables**.
- **Dataset seed (`python -m app.scripts.seed_dataset`):** `120` restaurants, `3000` dishes, `0` duplicates, `0` failures, `0` missing metadata (`0.718s`).
- **App startup smoke test:** `commerce-api` booted cleanly against migrated DB (`/health=200`, `/api/health/database=200 connected=True`, `/api/restaurants=200 total_items=20`).
- **Existing DB roundtrip (`twiggy_closure_existing_drill`):** `0005 → downgrade 0003 → upgrade head (0005)` → `fk:4 | ck:28 | idx:13` on `user_preferences` & `order_events`.
- **Backup & restore (`pg_dump -Fc`, `135K`):** Restored into `twiggy_closure_restore_drill` → `120 | 3000 | 0 orphans | pub=0005_order_events | genie=g001_genie_initial`.

## 3. Mandatory Pre-Migration Backup

1. Verify `current_database()`, host, and TLS mode (`?sslmode=require` on Neon/managed PG).
2. Capture a Neon PITR snapshot branch (or managed PG snapshot) **plus** a custom-format dump:
   ```bash
   pg_dump "$TARGET_DATABASE_URL" -Fc --no-owner --no-acl -f "twiggy_pre_0005_$(date -u +%Y%m%dT%H%M%SZ).dump"
   sha256sum twiggy_pre_0005_*.dump
   ```
3. Test-restore the dump into a temporary database before touching production and confirm row counts match. Drop the temporary database after verification.

## 4. Production Execution Steps

Run migrations **once** as a pre-deploy job (never concurrently from multiple API replicas):

```bash
# 1. Commerce API migrations (public schema)
python -m alembic current
python -m alembic upgrade head
python -m alembic current   # Expect: 0005_order_events (head)

# 2. Seed catalog ONLY on a brand-new empty database (idempotent)
python -m app.scripts.seed_dataset

# 3. Genie Agent migrations (genie schema)
python -m alembic current
python -m alembic upgrade head
python -m alembic current   # Expect: g001_genie_initial (head)
```

> Use a direct (non-PgBouncer transaction-pooled) connection URL for Alembic DDL operations.

## 5. Post-Migration Verification SQL

```sql
SELECT (SELECT count(*) FROM public.restaurants) AS restaurants,
       (SELECT count(*) FROM public.dishes) AS dishes,
       (SELECT count(*) FROM public.dishes d LEFT JOIN public.restaurants r ON d.restaurant_id = r.id WHERE r.id IS NULL) AS orphan_dishes,
       (SELECT count(*) FROM public.users) AS users,
       (SELECT count(*) FROM public.orders) AS orders;
SELECT version_num FROM public.alembic_version;          -- Expect: 0005_order_events
SELECT version_num FROM genie.alembic_version_genie;     -- Expect: g001_genie_initial
```

## 6. Post-Migration Application Smoke Check
1. `GET /health` (`200`), `GET /api/health/database` (`200`, `connected=true`).
2. `mcp-server` `GET /ready` (`200`), `genie-agent` `GET /health/ready` (`200`).
3. `web` `GET /healthz` (`200`, `Content-Type: text/plain`).
4. With a disposable test account: verify login, `GET /api/preferences` (`200`), order preview, and `GET /api/orders/{id}/events` (`text/event-stream`).

## 7. Rollback Procedure & Destructive-Downgrade Warning

- **Preferred rollback (application regression only):** Roll back container image tags to the previous release. Additive `0004`/`0005` tables and `preference_learning_enabled` (`DEFAULT true`) remain safe for `0003` application code.
- **WARNING — destructive downgrade:** `alembic downgrade 0003_group_orders_and_language` **permanently drops** `public.order_events`, `public.user_preferences`, and `user_profiles.preference_learning_enabled`. Capture a fresh backup before running any downgrade.
- **Full recovery:** Restore the verified pre-migration `pg_dump -Fc` snapshot (or Neon PITR branch) into a new database, confirm counts/revisions, and swap `DATABASE_URL` / `GENIE_DATABASE_URL`.
