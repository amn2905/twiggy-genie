# Database Code & Migration Verification Report

- **Audit date:** `2026-12-27`
- **Scope:** SQLAlchemy models, Alembic migrations (`0001`–`0005`, `g001`), constraints, indexes, pooling, transaction boundaries, and fresh disposable PG `18.6` rehearsal (dev & prod untouched).
- **Runbook:** [MIGRATION_EXECUTION_RUNBOOK.md](MIGRATION_EXECUTION_RUNBOOK.md)
- **Status:** **PASS**

## 1. Current Revision Separation

| Database | Current Revision | Target Release Revision | Notes |
| --- | --- | --- | --- |
| **Local dev (`twiggy_genie`)** | `0003_group_orders_and_language` | `0005_order_events` / `g001_genie_initial` | Verified untouched (`120\|3000\|1\|1\|0003_group_orders_and_language`) |
| **Isolated QA (`twiggy_genie_qa`)** | `0005_order_events` / `g001_genie_initial` | `0005_order_events` / `g001_genie_initial` | All disposable QA users cleaned (`leftover_qa_users=0`) |

## 2. Fresh Disposable PG `18.6` Rehearsal (`task-4155`, `2026-12-27`)

Executed against 3 temporary databases in `twiggy-qa-postgres` (all dropped afterwards):

- **Empty DB (`twiggy_closure_fresh_drill`):** `commerce-api` `0001→0002→0003→0004→0005_order_events` + `genie-agent` `→ g001_genie_initial` → **`TABLES=24`** — **PASS**.
- **Dataset seed (`python -m app.scripts.seed_dataset`):** `120` restaurants, `3000` dishes, `0` duplicates, `0` failures, `0` missing metadata, `0.718s` — **PASS**.
- **Actual app startup smoke:** `commerce-api` booted cleanly against `twiggy_closure_fresh_drill` (`GET /health=200`, `GET /api/health/database=200 connected=True`, `GET /api/restaurants=200 total_items=20`) — **PASS**.
- **Existing DB roundtrip (`twiggy_closure_existing_drill`):** `0005 → downgrade 0003 → upgrade head (0005)` → `EXIST_CONSTRAINTS=fk:4|ck:28|idx:13` — **PASS**.
- **Backup & restore (`pg_dump -Fc`, `135K`):** Restored into `twiggy_closure_restore_drill` → `RESTORE_COUNTS=120|3000|0|pub=0005_order_events|genie=g001_genie_initial` — **PASS**.

## 3. Connection Pool & Event-Loop Reliability Updates

- Added configurable `DB_POOL_TIMEOUT_SECONDS` (`10s` default, `1–120`) and `GENIE_DB_POOL_TIMEOUT_SECONDS` / `GENIE_DB_CONNECT_TIMEOUT_SECONDS`.
- Offloaded `order_simulator` DB ticks and group-order SSE polls to worker threads via `anyio.to_thread.run_sync`, and closed the dependency `Session` before `event_gen()` in `groups.py`.
- Wrapped SSE slot-release cleanup in `orders.py` with `anyio.CancelScope(shield=True)` so client disconnects cannot leak Redis ZSET leases (`G3-10` verified `recovered=200`).
