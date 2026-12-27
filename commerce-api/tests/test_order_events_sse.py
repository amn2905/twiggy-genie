"""Comprehensive unit, API, lifecycle, isolation, replay, and Redis Pub/Sub tests for G3 order events SSE."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.catalog import Dish, Restaurant
from app.models.order import Order, OrderStatusHistory
from app.models.order_event import OrderEvent
from app.services.order_events import (
    REDIS_CHANNEL_NAME,
    OrderEventBroker,
    make_event_id,
    parse_last_event_sequence,
    prune_old_order_events,
    record_order_event_in_tx,
    serialize_order_event,
)
from app.services.order_simulator import advance_due_orders


def _seed_basic_catalog(db: Session) -> None:
    db.add(
        Restaurant(
            id="RSSE1",
            name="SSE Spice Kitchen",
            city="Bengaluru",
            cuisine="South Indian",
            description="Test restaurant for SSE live order tracking.",
            lat=12.97,
            lng=77.59,
            rating=Decimal("4.6"),
            open_hours="08:00-23:00",
            is_open=True,
            price_band=2,
        )
    )
    db.add(
        Dish(
            id="DSSE1",
            restaurant_id="RSSE1",
            name="Masala Dosa",
            veg_type="veg",
            jain_friendly=True,
            spice_level=2,
            allergens=[],
            price=180,
            prep_minutes=12,
            rating=Decimal("4.5"),
            is_available=True,
        )
    )
    db.commit()


def _register(client: TestClient, *, email: str) -> dict:
    r = client.post(
        "/api/auth/register",
        json={
            "name": "SSE Tester",
            "email": email,
            "password": "StrongPassword!123",
            "city": "Bengaluru",
            "delivery_address": "12 MG Road, Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 800,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()

_FORBIDDEN_PAYLOAD_KEYS = frozenset(
    {
        "access_token",
        "jwt",
        "token",
        "bearer",
        "password",
        "password_hash",
        "confirmation_id",
        "email",
        "phone",
        "delivery_address",
        "secret",
    }
)


def _parse_sse_frames(raw_text: str) -> tuple[list[dict], list[str]]:
    events: list[dict] = []
    comments: list[str] = []
    cur_id = None
    cur_event = None
    cur_data: list[str] = []
    for line in raw_text.splitlines():
        if not line.strip():
            if cur_data:
                events.append(
                    {
                        "id": cur_id,
                        "event": cur_event,
                        "data": json.loads("\n".join(cur_data)),
                    }
                )
            cur_id, cur_event, cur_data = None, None, []
            continue
        if line.startswith(":"):
            comments.append(line[1:].strip())
        elif line.startswith("id:"):
            cur_id = line[3:].strip()
        elif line.startswith("event:"):
            cur_event = line[6:].strip()
        elif line.startswith("data:"):
            cur_data.append(line[5:].strip())
    if cur_data:
        events.append(
            {"id": cur_id, "event": cur_event, "data": json.loads("\n".join(cur_data))}
        )
    return events, comments


def _place_order(client: TestClient, auth_headers: dict[str, str], dish_id: str) -> dict:
    assert (
        client.post(
            "/api/cart/items",
            headers=auth_headers,
            json={"dish_id": dish_id, "quantity": 1},
        ).status_code
        == 201
    )
    prev = client.post("/api/checkout/preview", headers=auth_headers)
    assert prev.status_code == 201, prev.text
    placed = client.post(
        "/api/checkout/place-order",
        headers=auth_headers,
        json={"confirmation_id": prev.json()["confirmation_id"]},
    )
    assert placed.status_code == 201, placed.text
    return placed.json()


def test_event_id_and_cursor_parsing_unit():
    assert make_event_id(42) == "evt_ord_42"
    assert parse_last_event_sequence("evt_ord_123") == 123
    assert parse_last_event_sequence("  evt_ord_0  ") == 0
    assert parse_last_event_sequence(None) is None
    assert parse_last_event_sequence("") is None
    assert parse_last_event_sequence("malformed") is None
    assert parse_last_event_sequence("evt_ord_-5") is None
    assert parse_last_event_sequence("evt_ord_abc; DROP TABLE orders;") is None


def test_broker_user_slot_limit_and_slow_consumer_eviction():
    broker = OrderEventBroker()
    assert broker.try_acquire_user_slot("u1", 2) is True
    assert broker.try_acquire_user_slot("u1", 2) is True
    assert broker.try_acquire_user_slot("u1", 2) is False
    broker.release_user_slot("u1")
    assert broker.try_acquire_user_slot("u1", 2) is True
    broker.release_user_slot("u1")
    broker.release_user_slot("u1")

    async def _exercise_queue():
        q = broker.subscribe("ord-1", max_queue_size=2)
        broker._deliver_local({"order_id": "ord-1", "event_id": "evt_ord_1", "sequence": 1})
        broker._deliver_local({"order_id": "ord-1", "event_id": "evt_ord_2", "sequence": 2})
        broker._deliver_local({"order_id": "ord-1", "event_id": "evt_ord_3", "sequence": 3})
        await asyncio.sleep(0.01)
        items = []
        while not q.empty():
            items.append(q.get_nowait())
        broker.unsubscribe("ord-1", q)
        return items

    items = asyncio.run(_exercise_queue())
    assert [i["sequence"] for i in items] == [2, 3]
    assert broker.active_connections() == 0


def test_commit_rollback_dedup_and_retention_pruning(api_client: TestClient, db_session: Session):
    _seed_basic_catalog(db_session)
    reg = _register(api_client, email="ev-tx@example.com")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    order_data = _place_order(api_client, headers, "DSSE1")
    oid = uuid.UUID(order_data["id"])

    initial_events = list(
        db_session.execute(
            select(OrderEvent).where(OrderEvent.order_id == oid).order_by(OrderEvent.sequence.asc())
        ).scalars().all()
    )
    assert len(initial_events) == 1
    assert initial_events[0].status == "PLACED"
    assert initial_events[0].event_id.startswith("evt_ord_")

    # Verify serialized payload leaks zero sensitive fields.
    serialized = serialize_order_event(initial_events[0])
    assert _FORBIDDEN_PAYLOAD_KEYS.isdisjoint(set(serialized.keys()))
    assert serialized["is_terminal"] is False

    # Rolled-back transaction must leave ZERO persisted OrderEvent rows.
    order = db_session.execute(select(Order).where(Order.id == oid)).scalar_one()
    before_count = len(initial_events)
    hist_rb = OrderStatusHistory(
        order_id=oid,
        previous_status="PLACED",
        new_status="ACCEPTED",
        actor="simulator",
        changed_at=datetime.now(timezone.utc),
        description="Should roll back.",
    )
    db_session.add(hist_rb)
    db_session.flush()
    record_order_event_in_tx(
        db_session,
        order=order,
        history=hist_rb,
        previous_status="PLACED",
        new_status="ACCEPTED",
        actor="simulator",
    )
    db_session.rollback()
    after_rb = list(
        db_session.execute(select(OrderEvent).where(OrderEvent.order_id == oid)).scalars().all()
    )
    assert len(after_rb) == before_count

    # Unique history_id prevents duplicate event rows for the same transition.
    existing_hist = db_session.execute(
        select(OrderStatusHistory).where(OrderStatusHistory.order_id == oid).limit(1)
    ).scalar_one()
    dup_ev = OrderEvent(
        event_id=f"evt_dup_{uuid.uuid4().hex}",
        order_id=oid,
        user_id=order.user_id,
        history_id=existing_hist.id,
        event_type="order.status_changed",
        previous_status=None,
        status="PLACED",
        actor="user",
        message="dup",
        eta_minutes=20,
        occurred_at=datetime.now(timezone.utc),
    )
    db_session.add(dup_ev)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Retention pruning deletes expired rows only.
    old_row = db_session.execute(select(OrderEvent).where(OrderEvent.order_id == oid)).scalar_one()
    old_row.occurred_at = datetime.now(timezone.utc) - timedelta(days=40)
    db_session.commit()
    assert prune_old_order_events(db_session, retention_days=30) == 1
    assert (
        db_session.execute(select(OrderEvent).where(OrderEvent.order_id == oid)).scalar_one_or_none()
        is None
    )


def test_sse_auth_isolation_and_query_token_rejected(api_client: TestClient, db_session: Session):
    _seed_basic_catalog(db_session)
    # Check unauth before registering so TestClient cookie jar stays empty.
    api_client.cookies.clear()
    fake_id = uuid.uuid4()
    assert api_client.get(f"/api/orders/{fake_id}/events").status_code == 401
    assert (
        api_client.get(
            f"/api/orders/{fake_id}/events",
            headers={"Authorization": "Bearer not.a.real.jwt"},
        ).status_code
        == 401
    )

    user_a = _register(api_client, email="sse-a@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    order_a = _place_order(api_client, headers_a, "DSSE1")
    oid = order_a["id"]

    # Query-parameter JWT rejected even with valid Authorization header or standalone.
    api_client.cookies.clear()
    assert (
        api_client.get(f"/api/orders/{oid}/events?token={user_a['access_token']}").status_code
        == 401
    )
    assert (
        api_client.get(
            f"/api/orders/{oid}/events?token={user_a['access_token']}",
            headers=headers_a,
        ).status_code
        == 401
    )

    # User B cannot subscribe to User A's order (404, no existence leak).
    user_b = _register(api_client, email="sse-b@example.com")
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}
    assert api_client.get(f"/api/orders/{oid}/events", headers=headers_b).status_code == 404
    assert api_client.get(f"/api/orders/{uuid.uuid4()}/events", headers=headers_b).status_code == 404

    # Revoked JWT after logout is rejected.
    assert api_client.post("/api/auth/logout", headers=headers_a).status_code == 200
    api_client.cookies.clear()
    assert api_client.get(f"/api/orders/{oid}/events", headers=headers_a).status_code == 401


def test_full_lifecycle_events_replay_malformed_cursor_and_terminal_close(
    api_client: TestClient, db_session: Session
):
    _seed_basic_catalog(db_session)
    user = _register(api_client, email="sse-life@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    order_data = _place_order(api_client, headers, "DSSE1")
    oid = uuid.UUID(order_data["id"])

    settings = get_settings()
    base_time = datetime.now(timezone.utc) + timedelta(minutes=1)
    expected_statuses = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for idx, expected in enumerate(expected_statuses, start=1):
        moved = advance_due_orders(
            db_session,
            settings,
            now=base_time + timedelta(minutes=idx * 10),
        )
        assert len(moved) == 1
        assert moved[0].new_status == expected

    events = list(
        db_session.execute(
            select(OrderEvent).where(OrderEvent.order_id == oid).order_by(OrderEvent.sequence.asc())
        ).scalars().all()
    )
    assert [e.status for e in events] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
    seqs = [int(e.sequence) for e in events]
    assert seqs == sorted(set(seqs))

    # Replay after PLACED emits exact 4 missed events in order and closes on DELIVERED.
    with api_client.stream(
        "GET",
        f"/api/orders/{oid}/events",
        headers={**headers, "Last-Event-ID": events[0].event_id},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        assert resp.headers.get("x-accel-buffering") == "no"
        raw = "".join(resp.iter_text())
    parsed, _comments = _parse_sse_frames(raw)
    assert [f["data"]["status"] for f in parsed] == expected_statuses
    assert [f["data"]["event_id"] for f in parsed] == [e.event_id for e in events[1:]]
    assert parsed[-1]["data"]["is_terminal"] is True

    # Malformed cursor safely returns authoritative terminal snapshot (200, never 500).
    with api_client.stream(
        "GET",
        f"/api/orders/{oid}/events",
        headers={**headers, "Last-Event-ID": "corrupt-cursor"},
    ) as resp:
        assert resp.status_code == 200
        raw_bad = "".join(resp.iter_text())
    parsed_bad, _ = _parse_sse_frames(raw_bad)
    assert len(parsed_bad) == 1
    assert parsed_bad[0]["data"]["status"] == "DELIVERED"
    assert parsed_bad[0]["data"]["is_terminal"] is True

    # Future/foreign cursor falls back safely to authoritative snapshot.
    with api_client.stream(
        "GET",
        f"/api/orders/{oid}/events",
        headers={**headers, "Last-Event-ID": "evt_ord_999999999"},
    ) as resp:
        assert resp.status_code == 200
        raw_future = "".join(resp.iter_text())
    parsed_future, _ = _parse_sse_frames(raw_future)
    assert len(parsed_future) == 1
    assert parsed_future[0]["data"]["status"] == "DELIVERED"


def test_cancel_emits_terminal_event_and_closes_stream(
    api_client: TestClient, db_session: Session
):
    _seed_basic_catalog(db_session)
    user = _register(api_client, email="sse-cancel@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    order_data = _place_order(api_client, headers, "DSSE1")
    oid = order_data["id"]

    cancel = api_client.post(
        f"/api/orders/{oid}/cancel",
        headers=headers,
        json={"reason": "Testing live cancellation."},
    )
    assert cancel.status_code == 200

    # Simulator must ignore cancelled order.
    moved = advance_due_orders(
        db_session, get_settings(), now=datetime.now(timezone.utc) + timedelta(hours=2)
    )
    assert moved == []

    with api_client.stream("GET", f"/api/orders/{oid}/events", headers=headers) as resp:
        assert resp.status_code == 200
        raw = "".join(resp.iter_text())
    parsed, _ = _parse_sse_frames(raw)
    assert len(parsed) == 1
    assert parsed[0]["event"] == "order.cancelled"
    assert parsed[0]["data"]["status"] == "CANCELLED"
    assert parsed[0]["data"]["is_terminal"] is True


def test_redis_pubsub_cross_broker_delivery():
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url:
        pytest.skip("REDIS_URL is not configured in this test environment.")

    async def _run():
        pub_broker = OrderEventBroker()
        sub_broker = OrderEventBroker()
        pub_broker.configure_redis(redis_url)
        sub_broker.configure_redis(redis_url)
        await sub_broker.start_redis_listener()
        try:
            oid = f"test-ord-{uuid.uuid4().hex[:8]}"
            q = sub_broker.subscribe(oid)
            await asyncio.sleep(0.25)
            payload = {
                "event_id": "evt_ord_777",
                "sequence": 777,
                "event_type": "order.status_changed",
                "order_id": oid,
                "status": "PREPARING",
                "is_terminal": False,
            }
            pub_broker.publish_after_commit(payload)
            received = await asyncio.wait_for(q.get(), timeout=3.0)
            sub_broker.unsubscribe(oid, q)
            return received, REDIS_CHANNEL_NAME
        finally:
            await sub_broker.stop_redis_listener()

    got, chan = asyncio.run(_run())
    assert got["event_id"] == "evt_ord_777"
    assert got["status"] == "PREPARING"
    assert chan == "twiggy:order_events"
