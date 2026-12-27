# G3 Live Order Tracking Evaluation Report

- Generated: `2026-12-27T04:46:39.496445+00:00`
- Scenarios: **12/12 PASS** (`0 FAIL`)

## Metrics

| Metric | Value |
| --- | --- |
| Event publication latency (avg, incl. order commit) | `56.84 ms` |
| Event delivery latency (avg) | `32.87 ms` |
| Max concurrent SSE connections tested | `10` |
| Reconnection success rate | `100.0%` |
| Replay success rate (`Last-Event-ID`) | `100.0%` |
| Duplicate event rate | `0.00%` |
| REST fallback frequency | Client-only bounded-retry fallback (tested deterministically in web/src/lib/sse/orderStream.test.tsx; 0% triggered during healthy QA SSE run). |

## Scenarios

| ID | Scenario | Status | Details |
| --- | --- | --- | --- |
| G3-01 | Order placement publishes PLACED event to SSE | **PASS** | status=200, event_id=evt_ord_217, pub_ms=42.14, connect_ms=38.78 |
| G3-02 | Full live lifecycle PLACED->DELIVERED on single SSE stream | **PASS** | statuses=['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'], dups=0, duration_s=6.95 |
| G3-03 | Cancellation publishes terminal order.cancelled event live | **PASS** | events=['PLACED', 'CANCELLED'], delivery_ms=47.47 |
| G3-04 | Last-Event-ID replay recovers missed events without duplicates | **PASS** | replayed=['ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'], dups=0 |
| G3-05 | 3 concurrent tabs receive identical live transitions | **PASS** | counts=[2, 2, 2] |
| G3-06 | Malformed Last-Event-ID safely falls back to snapshot | **PASS** | status=200, count=1 |
| G3-07 | Auth & cross-user isolation enforced (401/404/no query JWT) | **PASS** | unauth=401, query_only=401, query_jwt=401, cross=404, revoked=401 |
| G3-08 | Terminal order SSE emits final state and closes promptly | **PASS** | elapsed_ms=45.08, status=DELIVERED |
| G3-09 | Event payloads contain zero secrets or PII fields | **PASS** | leaked=[], keys=['actor', 'eta_minutes', 'event_id', 'event_type', 'is_terminal', 'message', 'occurred_at', 'order_id', 'previous_status', 'sequence', 'status'] |
| G3-10 | Per-user SSE connection cap enforced (429) and released | **PASS** | cap=10, over=429, recovered=200 |
| G3-11 | SSE keepalive heartbeat emitted during idle window | **PASS** | comments=['keepalive', 'keepalive'], wait_s=12.5 |
| G3-12 | Redis Pub/Sub live wakeup bridges external publisher to SSE | **PASS** | events=['evt_ord_226', 'evt_ord_900001'], delivery_ms=12.35 |
