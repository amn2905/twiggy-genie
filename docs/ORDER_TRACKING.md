# Twiggy Genie — Live Order Tracking (G3)

> **Status:** Implemented and verified against the isolated QA stack (`twiggy_genie_qa` / `twiggy_genie_qa_test`). Migration `0005_order_events` is **not yet applied** to the development database (`twiggy_genie`) pending explicit release approval.

## 1. Architecture Overview

Twiggy Genie uses a **hybrid durable event log + multi-instance pub/sub + authenticated Fetch-SSE** design rather than 5-second polling or raw WebSockets:

1. **Authoritative Event Log (`public.order_events` in PostgreSQL):**
   - Written in the **exact same database transaction** as `OrderStatusHistory` inside `checkout_service.py`, `group_service.py`, `order_service.py`, and `order_simulator.py`.
   - Monotonic `BIGSERIAL sequence` primary key yields deterministic cursor IDs (`evt_ord_<sequence>`).
   - Unique foreign key `history_id → order_status_history.id` guarantees mathematical deduplication across concurrent simulator workers.
   - Rolled-back transactions persist **zero** events.
2. **Live Fan-Out & Multi-Instance Wakeup (`OrderEventBroker`):**
   - Live notifications are dispatched **strictly after `session.commit()` succeeds** via `publish_after_commit(...)`.
   - **Redis Pub/Sub (`twiggy:order_events`)** bridges notifications across multiple Commerce API instances without continuous per-client DB polling.
   - **In-process bounded queues (`asyncio.Queue(maxsize=32)`)** fan out events to connected streams; if a slow consumer fills its queue, the oldest notification is evicted so the order simulator is never blocked.
3. **Authenticated SSE Endpoint (`GET /api/orders/{order_id}/events`):**
   - Accepts `Authorization: Bearer <JWT>` **or** the existing `HttpOnly` session cookie (`credentials: "include"`).
   - **Query-parameter JWTs (`?token=`, `?access_token=`, `?jwt=`, `?auth=`) are rejected (`401 QUERY_TOKEN_FORBIDDEN`)** to prevent credential leakage in logs and referrers.
   - Strictly scoped to `order.user_id == user.id` (`404 ORDER_NOT_FOUND` for missing or cross-user orders).
   - Subscribes to the live broker **before** querying replay rows so no transition slips through the connect window, and closes the pooled SQLAlchemy session **before** entering the async streaming loop so idle SSE connections never exhaust PostgreSQL pool slots.
   - Sets `Cache-Control: no-cache, no-transform`, `Connection: keep-alive`, and `X-Accel-Buffering: no`.

## 2. Transport & Persistence Trade-offs

| Decision | Choice | Rationale |
| --- | --- | --- |
| Transport | **Server-Sent Events (Fetch `ReadableStream`)** | Order updates are unidirectional (server → client). Native `EventSource` cannot send `Authorization: Bearer` headers; Fetch-SSE avoids query-param JWT leaks while reusing the `HttpOnly` cookie on page reload. |
| Durability & Replay | **PostgreSQL `order_events`** | Survives server restarts and Redis restarts. Redis Pub/Sub provides live wakeup only; `Last-Event-ID` replay queries PostgreSQL. |
| Cross-Instance Scaling | **Redis Pub/Sub (`twiggy:order_events`)** | Any Commerce API instance can advance an order and wake SSE listeners attached to other instances. |
| Retention Policy | **30 days (`ORDER_EVENT_RETENTION_DAYS=30`)** | `prune_old_order_events()` removes expired rows. Clients presenting a pruned, malformed, or foreign `Last-Event-ID` safely receive an authoritative snapshot instead of HTTP 500. |

## 3. Event Contract

Every emitted event uses `event: order.status_changed` (or `order.cancelled` for cancellations) and `id: evt_ord_<sequence>`:

```json
{
  "event_id": "evt_ord_53",
  "sequence": 53,
  "event_type": "order.status_changed",
  "order_id": "order-uuid",
  "previous_status": "PLACED",
  "status": "ACCEPTED",
  "actor": "simulator",
  "occurred_at": "2026-12-27T02:56:54+00:00",
  "message": "Your order has been accepted.",
  "eta_minutes": 31,
  "is_terminal": false
}
```

Events intentionally omit sensitive and PII fields (`access_token`, `jwt`, `confirmation_id`, `password`, `email`, `phone`, `delivery_address`).

## 4. Resilience, Reconnection & REST Fallback

- **Heartbeats:** Server emits `: keepalive\n\n` every `ORDER_SSE_HEARTBEAT_SECONDS` (default `10.0s`) and `: connected\n\n` immediately on catch-up reconnects so HTTP 200 headers flush right away.
- **Connection Limits:** Per-user cap enforced via `ORDER_SSE_MAX_CONNS_PER_USER` (default `10`, returning `429 SSE_CONNECTION_LIMIT` and releasing the slot cleanly in `finally:`). Maximum stream duration is `ORDER_SSE_MAX_SECONDS` (default `300s`), prompting transparent client reconnect.
- **Client Behavior (`web/src/lib/sse/orderStream.ts`):**
  - Transitions to **`Live`** only after verified HTTP `200 text/event-stream`.
  - Tracks seen `event_id` values and highest `sequence` to drop duplicates and out-of-order frames.
  - Uses bounded exponential backoff (`1s → 2s → 4s → 8s → 16s`, max `5` retries) with `Last-Event-ID` on reconnect.
  - Enters **`REST fallback`** after exhausted retries, polling `GET /api/orders/{order_id}` every `10s` **only while the tab is visible**.
  - On `visibilitychange` returning to visible, reconciles immediately and attempts to re-establish SSE.
  - Stops permanently on terminal state (`DELIVERED` / `CANCELLED`), HTTP `401` / `403` / `404`, logout, or component unmount.

## 5. UI Integration

- **`OrderDetailPage` (`/orders/:orderId`):** Replaces unconditional 5-second polling with `useOrderLiveTracking`. Renders live connection state (`Connecting`, `Live`, `Reconnecting`, `REST fallback`, `Completed`), updated timestamps/ETA, and updates the React Query `["order", orderId]` cache in-place. Already-terminal orders open zero SSE connections.
- **Genie Chat (`OrderStatusCard` in `FoodResponseCards.tsx`):** Subscribes **only** for active non-terminal orders with an `order_id`. Updates status badge, customer-facing message, ETA, and timestamp **in-place** with zero duplicate chat messages.

## 6. Configuration Variables (`commerce-api`)

| Variable | Default | Description |
| --- | --- | --- |
| `ORDER_SSE_HEARTBEAT_SECONDS` | `10.0` | Idle SSE keepalive interval |
| `ORDER_SSE_MAX_SECONDS` | `300` | Max lifetime per SSE response before clean client reconnect |
| `ORDER_SSE_MAX_CONNS_PER_USER` | `10` | Per-user concurrent SSE stream cap (`429` above limit) |
| `ORDER_EVENT_RETENTION_DAYS` | `30` | Retention horizon for `prune_old_order_events()` |
| `ORDER_EVENT_MAX_PER_ORDER` | `50` | Max replay batch per connect |
| `REDIS_URL` | `""` | Enables Redis Pub/Sub cross-instance wakeup (`twiggy:order_events`) |

## 7. Measured QA Results (`qa/results/live_order_tracking_eval/`)

- **12/12 PASS** across live lifecycle, cancellation, `Last-Event-ID` replay, 3 concurrent tabs, malformed cursor fallback, auth/isolation (`401`/`404`/query-JWT), terminal close, redaction, per-user cap (`429`), keepalive heartbeats, and Redis Pub/Sub cross-instance delivery.
- **Server restart recovery verified:** Client disconnected after `PLACED`, `twiggy-qa-commerce-api` restarted, order advanced through `ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, and client reconnected with `Last-Event-ID` to recover all 4 missed events with `0` duplicates.
- Event publication latency (avg, incl. order commit): **`24.77 ms`**
- Event delivery latency (avg): **`18.76 ms`** (`5.4 ms` Redis Pub/Sub probe)
- Max concurrent SSE connections verified: **`10`**
- Reconnection & replay success rate: **`100.0%`**
- Duplicate event rate: **`0.00%`**

## 8. Known Limitations

- **Order simulator only:** Status transitions (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) are simulated locally; no real restaurant POS or courier GPS telemetry exists.
- **Redis Pub/Sub ephemerality:** Redis Pub/Sub is not durable by itself; durability and replay rely on PostgreSQL `order_events`.
- **Single-process per-user SSE counter:** `try_acquire_user_slot` is tracked per API worker process; multi-replica deployments enforce `ORDER_SSE_MAX_CONNS_PER_USER` per replica unless moved to Redis counters.
- **Dev DB migration pending:** `0005_order_events` has been applied only to `twiggy_genie_qa` and `twiggy_genie_qa_test`.
