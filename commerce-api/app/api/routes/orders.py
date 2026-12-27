"""User-scoped order tracking, history, and cancellation routes."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import anyio
from fastapi import APIRouter, Body, Depends, Header, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_jwt_user, get_db, require_user_or_mcp_scope
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.order import Order
from app.models.order_event import OrderEvent
from app.models.user import User
from app.schemas.order import CancelOrderRequest, OrderDetailResponse, OrderSummaryResponse
from app.services.order_events import (
    TERMINAL_ORDER_STATUSES,
    build_snapshot_event_payload,
    format_sse_frame,
    list_order_events_since,
    order_event_broker,
    parse_last_event_sequence,
    serialize_order_event,
)
from app.services.order_service import (
    cancel_user_order,
    get_user_order,
    list_user_orders,
    serialize_order_detail,
    serialize_order_summary,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("", response_model=list[OrderSummaryResponse], status_code=status.HTTP_200_OK)
def get_orders(
    user: User = Depends(require_user_or_mcp_scope("mcp:read")),
    db: Session = Depends(get_db),
) -> list[OrderSummaryResponse]:
    """List orders belonging strictly to the authenticated user."""
    orders = list_user_orders(db, user.id)
    return [serialize_order_summary(order) for order in orders]


@router.get("/{order_id}", response_model=OrderDetailResponse, status_code=status.HTTP_200_OK)
def get_order_detail(
    order_id: uuid.UUID,
    user: User = Depends(require_user_or_mcp_scope("mcp:read")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    """Return a single user-owned order with immutable items and status history."""
    order = get_user_order(db, user.id, order_id)
    return serialize_order_detail(order)


@router.post("/{order_id}/cancel", response_model=OrderDetailResponse, status_code=status.HTTP_200_OK)
def cancel_order(
    order_id: uuid.UUID,
    payload: CancelOrderRequest | None = Body(default=None),
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    """Cancel a user-owned order if still in a cancellable lifecycle state."""
    reason = payload.reason if payload else None
    order = cancel_user_order(db, user.id, order_id, reason=reason)
    return serialize_order_detail(order)


_FORBIDDEN_QUERY_TOKEN_KEYS = ("token", "access_token", "jwt", "auth")


@router.get("/{order_id}/events", status_code=status.HTTP_200_OK)
async def stream_order_events(
    order_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Authenticated SSE stream for real-time updates on a single user-owned order.

    Security notes:
    - Accepts Bearer JWT header or existing HttpOnly session cookie only; query-param
      JWTs are rejected to prevent credential leakage in access logs/referrers.
    - Strictly scoped to `order.user_id == user.id` (returns 404 otherwise).
    - Subscribes to the live broker BEFORE querying replay rows so no transition is
      lost in the connect window, and closes the DB session before awaiting live events
      so idle SSE streams never exhaust the PostgreSQL connection pool.
    """
    for key in _FORBIDDEN_QUERY_TOKEN_KEYS:
        if key in request.query_params:
            raise AppError(
                "Authentication tokens must not be passed in query parameters.",
                code="QUERY_TOKEN_FORBIDDEN",
                status_code=401,
            )

    order = db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise AppError("Order not found.", code="ORDER_NOT_FOUND", status_code=404)

    order_id_str = str(order.id)
    user_id_str = str(user.id)

    lease_id = await anyio.to_thread.run_sync(
        lambda: order_event_broker.acquire_user_slot(
            user_id_str,
            settings.order_sse_max_conns_per_user,
            lease_seconds=settings.order_sse_lease_seconds,
        )
    )
    if lease_id is None:
        raise AppError(
            "Too many active order-tracking streams for this account.",
            code="SSE_CONNECTION_LIMIT",
            status_code=429,
        )

    q: asyncio.Queue[dict[str, Any]] | None = None
    try:
        # Subscribe BEFORE reading DB replay so concurrent commits cannot slip past.
        q = order_event_broker.subscribe(order_id_str)
        after_seq = parse_last_event_sequence(last_event_id)

        initial_payloads: list[dict[str, Any]] = []
        if after_seq is not None:
            missed = list_order_events_since(
                db,
                user_id=user.id,
                order_id=order_id,
                after_sequence=after_seq,
                limit=settings.order_event_max_per_order,
            )
            if missed:
                initial_payloads.extend(serialize_order_event(ev) for ev in missed)
            else:
                latest_ev = db.execute(
                    select(OrderEvent)
                    .where(OrderEvent.order_id == order_id, OrderEvent.user_id == user.id)
                    .order_by(OrderEvent.sequence.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if latest_ev is None:
                    initial_payloads.append(build_snapshot_event_payload(order, None))
                elif int(latest_ev.sequence) != after_seq or order.status in TERMINAL_ORDER_STATUSES:
                    # Pruned/foreign/higher cursor or already-terminal order: emit authoritative snapshot.
                    initial_payloads.append(build_snapshot_event_payload(order, latest_ev))
        else:
            latest_ev = db.execute(
                select(OrderEvent)
                .where(OrderEvent.order_id == order_id, OrderEvent.user_id == user.id)
                .order_by(OrderEvent.sequence.desc())
                .limit(1)
            ).scalar_one_or_none()
            initial_payloads.append(build_snapshot_event_payload(order, latest_ev))

        is_already_terminal = order.status in TERMINAL_ORDER_STATUSES
    except Exception:
        if q is not None:
            order_event_broker.unsubscribe(order_id_str, q)
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(order_event_broker.release_user_slot, user_id_str, lease_id)
        raise
    finally:
        # Release pooled DB connection before entering async streaming loop.
        db.close()

    async def _event_generator() -> AsyncIterator[str]:
        sent_ids: set[str] = set()
        last_seq = after_seq if after_seq is not None else -1
        # If cursor is mismatched/pruned and we fell back to a snapshot, reset monotonic baseline.
        if initial_payloads and after_seq is not None:
            first_seq = int(initial_payloads[0].get("sequence", 0))
            if first_seq <= after_seq:
                last_seq = -1

        try:
            if not initial_payloads:
                # Flush HTTP 200 headers immediately when client is already caught up.
                yield ": connected\n\n"
            for payload in initial_payloads:
                eid = str(payload["event_id"])
                seq = int(payload.get("sequence", 0))
                if eid in sent_ids:
                    continue
                sent_ids.add(eid)
                if seq > last_seq:
                    last_seq = seq
                yield format_sse_frame(str(payload["event_type"]), eid, payload)
                if payload.get("is_terminal") or payload.get("status") in TERMINAL_ORDER_STATUSES:
                    return

            if is_already_terminal:
                return

            deadline = time.monotonic() + float(settings.order_sse_max_seconds)
            while True:
                if await request.is_disconnected():
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    yield ": reconnect\n\n"
                    return
                wait_seconds = min(float(settings.order_sse_heartbeat_seconds), max(0.1, remaining))
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=wait_seconds)
                except asyncio.TimeoutError:
                    if await request.is_disconnected():
                        return
                    await anyio.to_thread.run_sync(
                        lambda: order_event_broker.renew_user_slot(
                            user_id_str,
                            lease_id,
                            lease_seconds=settings.order_sse_lease_seconds,
                        )
                    )
                    yield ": keepalive\n\n"
                    continue

                if str(payload.get("order_id", "")) != order_id_str:
                    continue
                eid = str(payload.get("event_id", ""))
                seq = int(payload.get("sequence", 0))
                if not eid or eid in sent_ids or seq <= last_seq:
                    continue
                sent_ids.add(eid)
                last_seq = seq
                yield format_sse_frame(str(payload.get("event_type", "order.status_changed")), eid, payload)
                if payload.get("is_terminal") or payload.get("status") in TERMINAL_ORDER_STATUSES:
                    return
        except asyncio.CancelledError:
            return
        finally:
            if q is not None:
                order_event_broker.unsubscribe(order_id_str, q)
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(order_event_broker.release_user_slot, user_id_str, lease_id)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
