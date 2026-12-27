"""Durable PostgreSQL order-event log + multi-instance Redis Pub/Sub & in-process SSE broker.

Design guarantees:
1. Event rows (`public.order_events`) are written in the SAME DB transaction as
   `OrderStatusHistory` (unique `history_id`), so rolled-back transitions produce
   ZERO events and concurrent ticks cannot produce duplicate events.
2. Live notifications are published STRICTLY AFTER `session.commit()` succeeds.
3. Redis Pub/Sub (`twiggy:order_events`) provides cross-instance live wakeup without
   continuous per-client DB polling; an in-process bounded `asyncio.Queue` bus serves
   single-instance/test setups even when Redis is unavailable.
4. Slow consumers never block the order simulator (`put_nowait` drops notification
   rather than awaiting; client reconciles via `Last-Event-ID` replay / REST fallback).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.order import Order, OrderStatusHistory
from app.models.order_event import OrderEvent
from app.utils.text import sanitize_untrusted_text

logger = logging.getLogger(__name__)

REDIS_CHANNEL_NAME = "twiggy:order_events"
TERMINAL_ORDER_STATUSES = frozenset({"DELIVERED", "CANCELLED"})
_EVENT_ID_SEQ_RE = re.compile(r"^evt_ord_(\d+)$")

_STATUS_MESSAGES: dict[str, str] = {
    "PLACED": "Your order has been placed.",
    "ACCEPTED": "Your order has been accepted.",
    "PREPARING": "Your restaurant has started preparing your order.",
    "OUT_FOR_DELIVERY": "Your order is out for delivery.",
    "DELIVERED": "Your order has been delivered.",
    "CANCELLED": "Your order has been cancelled.",
}


def make_event_id(sequence: int) -> str:
    return f"evt_ord_{int(sequence)}"


def parse_last_event_sequence(raw_last_event_id: str | None) -> int | None:
    """Safely parse `Last-Event-ID`; malformed values return None (never raises 500)."""
    if not raw_last_event_id:
        return None
    cleaned = raw_last_event_id.strip()
    m = _EVENT_ID_SEQ_RE.match(cleaned)
    if not m:
        return None
    val = int(m.group(1))
    return val if val >= 0 else None


def serialize_order_event(ev: OrderEvent) -> dict[str, Any]:
    """Build non-sensitive customer-facing event payload (no tokens/secrets/PII)."""
    return {
        "event_id": ev.event_id,
        "sequence": int(ev.sequence),
        "event_type": ev.event_type,
        "order_id": str(ev.order_id),
        "previous_status": ev.previous_status,
        "status": ev.status,
        "actor": ev.actor,
        "occurred_at": ev.occurred_at.isoformat(),
        "message": ev.message,
        "eta_minutes": ev.eta_minutes,
        "is_terminal": ev.status in TERMINAL_ORDER_STATUSES,
    }


def record_order_event_in_tx(
    session: Session,
    *,
    order: Order,
    history: OrderStatusHistory,
    previous_status: str | None,
    new_status: str,
    actor: str,
    message: str | None = None,
    occurred_at: datetime | None = None,
) -> OrderEvent:
    """Insert an `OrderEvent` inside the caller's active transaction (call before commit!)."""
    event_type = "order.cancelled" if new_status == "CANCELLED" else "order.status_changed"
    safe_msg = sanitize_untrusted_text(message or _STATUS_MESSAGES.get(new_status, f"Order status: {new_status}."))[:300]
    ev = OrderEvent(
        event_id=f"evt_tmp_{uuid.uuid4().hex}",
        order_id=order.id,
        user_id=order.user_id,
        history_id=history.id,
        event_type=event_type,
        previous_status=previous_status,
        status=new_status,
        actor=actor,
        message=safe_msg,
        eta_minutes=order.eta_minutes,
        occurred_at=occurred_at or history.changed_at,
    )
    session.add(ev)
    session.flush()
    ev.event_id = make_event_id(ev.sequence)
    session.flush()
    return ev


def list_order_events_since(
    session: Session,
    *,
    user_id: uuid.UUID,
    order_id: uuid.UUID,
    after_sequence: int | None = None,
    limit: int = 50,
) -> list[OrderEvent]:
    """Fetch user-scoped ordered events after `after_sequence` (single indexed query)."""
    stmt = select(OrderEvent).where(
        OrderEvent.order_id == order_id,
        OrderEvent.user_id == user_id,
    )
    if after_sequence is not None:
        stmt = stmt.where(OrderEvent.sequence > after_sequence)
    stmt = stmt.order_by(OrderEvent.sequence.asc()).limit(max(1, min(limit, 200)))
    return list(session.execute(stmt).scalars().all())


def build_snapshot_event_payload(order: Order, latest_event: OrderEvent | None) -> dict[str, Any]:
    """Authoritative snapshot payload sent on fresh connect or expired cursor fallback."""
    seq = int(latest_event.sequence) if latest_event is not None else 0
    evt_id = latest_event.event_id if latest_event is not None else f"evt_ord_{seq}"
    msg = (
        latest_event.message
        if latest_event is not None
        else _STATUS_MESSAGES.get(order.status, f"Order status: {order.status}.")
    )
    ts = latest_event.occurred_at if latest_event is not None else order.status_updated_at
    return {
        "event_id": evt_id,
        "sequence": seq,
        "event_type": "order.cancelled" if order.status == "CANCELLED" else "order.status_changed",
        "order_id": str(order.id),
        "previous_status": latest_event.previous_status if latest_event is not None else None,
        "status": order.status,
        "actor": latest_event.actor if latest_event is not None else "system",
        "occurred_at": ts.isoformat(),
        "message": msg,
        "eta_minutes": order.eta_minutes,
        "is_terminal": order.status in TERMINAL_ORDER_STATUSES,
    }


def prune_old_order_events(
    session: Session,
    *,
    retention_days: int = 30,
    now: datetime | None = None,
) -> int:
    """Bounded retention cleanup for expired `order_events` rows."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    res = session.execute(delete(OrderEvent).where(OrderEvent.occurred_at < cutoff))
    session.commit()
    return int(res.rowcount or 0)


def format_sse_frame(event_type: str, event_id: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    return f"id: {event_id}\nevent: {event_type}\ndata: {payload}\n\n"


SSE_SLOTS_KEY_PREFIX = "twiggy:sse:conns"

# Atomic Redis Lua scripts for distributed, ownership-aware, lease-backed SSE connection limits.
_LUA_ACQUIRE_SSE_SLOT = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
local count = redis.call('ZCARD', KEYS[1])
if count >= tonumber(ARGV[2]) then
  return {0, count}
end
redis.call('ZADD', KEYS[1], tonumber(ARGV[3]), ARGV[4])
redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[5]))
return {1, count + 1}
"""

_LUA_RENEW_SSE_SLOT = """
local updated = redis.call('ZADD', KEYS[1], 'XX', tonumber(ARGV[1]), ARGV[2])
if updated ~= nil then
  redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[3]))
end
return updated
"""

_LUA_RELEASE_SSE_SLOT = """
return redis.call('ZREM', KEYS[1], ARGV[1])
"""


class OrderEventBroker:
    """Process-local bounded fan-out bus with Redis Pub/Sub and distributed ZSET SSE leases."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = {}
        self._local_leases: dict[str, dict[str, float]] = {}
        self._legacy_conn_stack: dict[str, list[str]] = {}
        self._redis_url: str = ""
        self._redis_max_connections: int = 50
        self._pub_redis = None
        self._slot_redis = None
        self._sub_task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None

    def configure_redis(self, redis_url: str, *, max_connections: int = 50) -> None:
        with self._lock:
            self._redis_url = (redis_url or "").strip()
            self._redis_max_connections = max(5, int(max_connections))
            self._slot_redis = None
            self._pub_redis = None

    def _get_slot_redis(self):
        if not self._redis_url:
            return None
        with self._lock:
            if self._slot_redis is not None:
                return self._slot_redis
            try:
                import redis

                self._slot_redis = redis.Redis.from_url(
                    self._redis_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                    max_connections=self._redis_max_connections,
                    health_check_interval=30,
                )
                return self._slot_redis
            except Exception as exc:
                logger.warning(
                    "order_sse_limit_redis_init_failed",
                    extra={"extra_fields": {"error_type": type(exc).__name__}},
                )
                return None

    def _slot_key(self, user_id: str) -> str:
        return f"{SSE_SLOTS_KEY_PREFIX}:{user_id}"

    def acquire_user_slot(
        self,
        user_id: str,
        limit: int,
        *,
        lease_seconds: int = 45,
        conn_id: str | None = None,
    ) -> str | None:
        """Atomically acquire a leased per-user SSE slot (Redis ZSET first, local fallback).

        Returns the unique `conn_id` lease token on success, or `None` if limit is reached.
        """
        cid = conn_id or f"sse_{uuid.uuid4().hex}"
        lease_ms = max(5000, int(lease_seconds) * 1000)
        set_ttl_ms = lease_ms * 2
        now_ms = int(time.time() * 1000)
        expire_ms = now_ms + lease_ms

        r_cli = self._get_slot_redis()
        if r_cli is not None:
            try:
                res = r_cli.eval(
                    _LUA_ACQUIRE_SSE_SLOT,
                    1,
                    self._slot_key(user_id),
                    now_ms,
                    int(limit),
                    expire_ms,
                    cid,
                    set_ttl_ms,
                )
                return cid if int(res[0]) == 1 else None
            except Exception as exc:
                logger.warning(
                    "order_sse_limit_redis_fallback",
                    extra={"extra_fields": {"op": "acquire", "error_type": type(exc).__name__}},
                )

        now_mono = time.monotonic()
        with self._lock:
            leases = self._local_leases.setdefault(user_id, {})
            expired = [k for k, exp in leases.items() if exp <= now_mono]
            for k in expired:
                leases.pop(k, None)
            if len(leases) >= limit:
                return None
            leases[cid] = now_mono + float(max(5, lease_seconds))
            return cid

    def renew_user_slot(self, user_id: str, conn_id: str, *, lease_seconds: int = 45) -> bool:
        """Extend an active lease on heartbeat; returns False if slot is no longer present."""
        if not conn_id:
            return False
        lease_ms = max(5000, int(lease_seconds) * 1000)
        set_ttl_ms = lease_ms * 2
        expire_ms = int(time.time() * 1000) + lease_ms

        r_cli = self._get_slot_redis()
        if r_cli is not None:
            try:
                r_cli.eval(
                    _LUA_RENEW_SSE_SLOT,
                    1,
                    self._slot_key(user_id),
                    expire_ms,
                    conn_id,
                    set_ttl_ms,
                )
                return True
            except Exception as exc:
                logger.warning(
                    "order_sse_limit_redis_fallback",
                    extra={"extra_fields": {"op": "renew", "error_type": type(exc).__name__}},
                )

        with self._lock:
            leases = self._local_leases.get(user_id)
            if not leases or conn_id not in leases:
                return False
            leases[conn_id] = time.monotonic() + float(max(5, lease_seconds))
            return True

    def try_acquire_user_slot(self, user_id: str, limit: int, *, lease_seconds: int = 45) -> bool:
        """Backward-compatible boolean wrapper around `acquire_user_slot`."""
        cid = self.acquire_user_slot(user_id, limit, lease_seconds=lease_seconds)
        if cid is None:
            return False
        with self._lock:
            self._legacy_conn_stack.setdefault(user_id, []).append(cid)
        return True

    def release_user_slot(self, user_id: str, conn_id: str | None = None) -> None:
        """Ownership-aware idempotent slot release (duplicate release is a safe no-op)."""
        cid = conn_id
        if cid is None:
            with self._lock:
                stack = self._legacy_conn_stack.get(user_id)
                if stack:
                    cid = stack.pop()
                    if not stack:
                        self._legacy_conn_stack.pop(user_id, None)
        if not cid:
            return

        r_cli = self._get_slot_redis()
        if r_cli is not None:
            try:
                r_cli.eval(_LUA_RELEASE_SSE_SLOT, 1, self._slot_key(user_id), cid)
            except Exception as exc:
                logger.warning(
                    "order_sse_limit_redis_fallback",
                    extra={"extra_fields": {"op": "release", "error_type": type(exc).__name__}},
                )

        with self._lock:
            leases = self._local_leases.get(user_id)
            if leases is not None:
                leases.pop(cid, None)
                if not leases:
                    self._local_leases.pop(user_id, None)

    def active_user_slot_count(self, user_id: str) -> int:
        """Return active non-expired lease count for diagnostics/tests."""
        r_cli = self._get_slot_redis()
        if r_cli is not None:
            try:
                now_ms = int(time.time() * 1000)
                r_cli.zremrangebyscore(self._slot_key(user_id), "-inf", now_ms)
                return int(r_cli.zcard(self._slot_key(user_id)))
            except Exception:
                pass
        now_mono = time.monotonic()
        with self._lock:
            leases = self._local_leases.get(user_id, {})
            return sum(1 for exp in leases.values() if exp > now_mono)

    def active_connections(self) -> int:
        with self._lock:
            return sum(len(items) for items in self._subscribers.values())

    def subscribe(self, order_id: str, *, max_queue_size: int = 32) -> asyncio.Queue[dict[str, Any]]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=max_queue_size)
        with self._lock:
            self._subscribers.setdefault(order_id, []).append((loop, q))
        return q

    def unsubscribe(self, order_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            items = self._subscribers.get(order_id)
            if not items:
                return
            remaining = [(lp, existing) for lp, existing in items if existing is not q]
            if remaining:
                self._subscribers[order_id] = remaining
            else:
                self._subscribers.pop(order_id, None)

    def _deliver_local(self, payload: dict[str, Any]) -> None:
        oid = str(payload.get("order_id", ""))
        if not oid:
            return
        with self._lock:
            targets = list(self._subscribers.get(oid, ()))
        for loop, q in targets:
            def _push(target_q: asyncio.Queue[dict[str, Any]] = q, item: dict[str, Any] = payload) -> None:
                if target_q.full():
                    try:
                        target_q.get_nowait()  # evict oldest so slow consumer never blocks publisher
                    except asyncio.QueueEmpty:
                        pass
                try:
                    target_q.put_nowait(item)
                except asyncio.QueueFull:
                    pass
            try:
                loop.call_soon_threadsafe(_push)
            except RuntimeError:
                continue

    def publish_after_commit(self, payload: dict[str, Any]) -> None:
        """Publish an already-committed order event locally and to Redis Pub/Sub (never raises)."""
        self._deliver_local(payload)
        if not self._redis_url:
            return
        try:
            with self._lock:
                if self._pub_redis is None:
                    import redis

                    self._pub_redis = redis.Redis.from_url(
                        self._redis_url,
                        socket_connect_timeout=0.5,
                        socket_timeout=0.5,
                        max_connections=self._redis_max_connections,
                        health_check_interval=30,
                    )
                pub_cli = self._pub_redis
            pub_cli.publish(REDIS_CHANNEL_NAME, json.dumps(payload, separators=(",", ":")))
        except Exception as exc:
            logger.warning(
                "order_event_redis_publish_failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )

    async def start_redis_listener(self) -> None:
        if not self._redis_url or self._sub_task is not None:
            return
        self._stop_event = asyncio.Event()
        self._sub_task = asyncio.create_task(self._listen_loop(self._stop_event))

    async def stop_redis_listener(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        if self._sub_task is not None:
            try:
                await asyncio.wait_for(self._sub_task, timeout=3.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._sub_task.cancel()
            self._sub_task = None

    async def _listen_loop(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            pubsub = None
            client = None
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(
                    self._redis_url,
                    socket_connect_timeout=1.0,
                    socket_timeout=2.0,
                )
                pubsub = client.pubsub()
                await pubsub.subscribe(REDIS_CHANNEL_NAME)
                while not stop_event.is_set():
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and msg.get("type") == "message":
                        raw = msg.get("data")
                        if isinstance(raw, bytes):
                            raw = raw.decode("utf-8", errors="ignore")
                        if isinstance(raw, str):
                            try:
                                payload = json.loads(raw)
                                if isinstance(payload, dict):
                                    self._deliver_local(payload)
                            except json.JSONDecodeError:
                                continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(
                    "order_event_redis_listener_error",
                    extra={"extra_fields": {"error_type": type(exc).__name__}},
                )
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
            finally:
                if pubsub is not None:
                    try:
                        await pubsub.aclose()
                    except Exception:
                        pass
                if client is not None:
                    try:
                        await client.aclose()
                    except Exception:
                        pass


# Singleton broker shared across Commerce API routes and background simulator.
order_event_broker = OrderEventBroker()
