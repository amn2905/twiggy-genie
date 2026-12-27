"""Tests for Redis-backed distributed, atomic, ownership-aware, TTL-leased SSE connection limits."""

from __future__ import annotations

import os
import threading
import time
import uuid

import pytest

from app.services.order_events import OrderEventBroker


def _require_redis() -> str:
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        pytest.skip("REDIS_URL is not configured.")
    return url


def test_distributed_sse_slots_across_two_brokers_and_ownership_release():
    redis_url = _require_redis()
    worker_a = OrderEventBroker()
    worker_b = OrderEventBroker()
    worker_a.configure_redis(redis_url)
    worker_b.configure_redis(redis_url)

    uid_1 = f"dist-u1-{uuid.uuid4().hex[:8]}"
    uid_2 = f"dist-u2-{uuid.uuid4().hex[:8]}"

    # Combined cap across worker_a + worker_b == 2 for uid_1.
    c1 = worker_a.acquire_user_slot(uid_1, limit=2, lease_seconds=15)
    c2 = worker_b.acquire_user_slot(uid_1, limit=2, lease_seconds=15)
    c3 = worker_a.acquire_user_slot(uid_1, limit=2, lease_seconds=15)
    assert c1 is not None
    assert c2 is not None
    assert c3 is None  # Blocked globally across workers!

    # Different user is isolated.
    other = worker_b.acquire_user_slot(uid_2, limit=2, lease_seconds=15)
    assert other is not None

    # Wrong owner / duplicate release must NOT release active slot c1 or c2.
    worker_b.release_user_slot(uid_1, "sse_fake_non_owner")
    assert worker_a.active_user_slot_count(uid_1) == 2

    worker_a.release_user_slot(uid_1, c1)
    worker_a.release_user_slot(uid_1, c1)  # duplicate release is idempotent no-op
    assert worker_b.active_user_slot_count(uid_1) == 1

    # Freed slot becomes immediately available on worker_b.
    c4 = worker_b.acquire_user_slot(uid_1, limit=2, lease_seconds=15)
    assert c4 is not None

    worker_b.release_user_slot(uid_1, c2)
    worker_b.release_user_slot(uid_1, c4)
    worker_b.release_user_slot(uid_2, other)
    assert worker_a.active_user_slot_count(uid_1) == 0
    assert worker_b.active_user_slot_count(uid_2) == 0


def test_concurrent_acquisition_respects_atomic_limit():
    redis_url = _require_redis()
    uid = f"conc-{uuid.uuid4().hex[:8]}"
    limit = 3
    acquired: list[str] = []
    lock = threading.Lock()

    def _try():
        b = OrderEventBroker()
        b.configure_redis(redis_url)
        cid = b.acquire_user_slot(uid, limit=limit, lease_seconds=15)
        if cid:
            with lock:
                acquired.append(cid)

    threads = [threading.Thread(target=_try) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(acquired) == limit
    cleaner = OrderEventBroker()
    cleaner.configure_redis(redis_url)
    for cid in acquired:
        cleaner.release_user_slot(uid, cid)
    assert cleaner.active_user_slot_count(uid) == 0


def test_crashed_worker_lease_ttl_recovery():
    redis_url = _require_redis()
    crashed = OrderEventBroker()
    healthy = OrderEventBroker()
    crashed.configure_redis(redis_url)
    healthy.configure_redis(redis_url)

    uid = f"ttl-{uuid.uuid4().hex[:8]}"
    # Simulate crashed worker holding expired lease directly in Redis ZSET.
    import redis

    rc = redis.Redis.from_url(redis_url)
    past_ms = int(time.time() * 1000) - 5000
    rc.zadd(f"twiggy:sse:conns:{uid}", {"sse_crashed_stale": past_ms})
    rc.pexpire(f"twiggy:sse:conns:{uid}", 30000)
    rc.close()

    # Healthy worker atomically prunes stale lease and acquires slot with limit=1.
    cid = healthy.acquire_user_slot(uid, limit=1, lease_seconds=10)
    assert cid is not None
    assert healthy.renew_user_slot(uid, cid, lease_seconds=15) is True
    healthy.release_user_slot(uid, cid)
    assert healthy.active_user_slot_count(uid) == 0


def test_redis_unavailable_falls_back_safely_without_blocking_publish():
    broken = OrderEventBroker()
    broken.configure_redis("redis://127.0.0.1:1/0")  # unreachable port
    uid = f"down-{uuid.uuid4().hex[:8]}"
    c1 = broken.acquire_user_slot(uid, limit=1, lease_seconds=10)
    c2 = broken.acquire_user_slot(uid, limit=1, lease_seconds=10)
    assert c1 is not None
    assert c2 is None
    # Publishing must never raise even when Redis is unreachable.
    broken.publish_after_commit({"order_id": "ord-x", "event_id": "evt_ord_1", "sequence": 1})
    broken.release_user_slot(uid, c1)
    assert broken.active_user_slot_count(uid) == 0
