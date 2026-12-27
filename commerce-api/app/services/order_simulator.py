"""Concurrency-safe order status simulator for live tracking demonstration.

Advances orders deterministically along:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED

Uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` so multiple worker instances
never duplicate transitions or process the same order concurrently. Cancelled and
delivered orders are never touched.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import anyio
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.order import Order, OrderStatusHistory
from app.services.order_events import (
    order_event_broker,
    record_order_event_in_tx,
    serialize_order_event,
)

logger = logging.getLogger(__name__)

NEXT_STATUS_MAP: dict[str, tuple[str, str]] = {
    "PLACED": ("ACCEPTED", "Restaurant accepted the order (simulated)."),
    "ACCEPTED": ("PREPARING", "Kitchen started preparing your dishes (simulated)."),
    "PREPARING": ("OUT_FOR_DELIVERY", "Delivery partner picked up the order (simulated)."),
    "OUT_FOR_DELIVERY": ("DELIVERED", "Order delivered to your address (simulated)."),
}


@dataclass(frozen=True)
class TransitionRecord:
    """Summary of one simulated transition executed in a tick."""

    order_id: str
    order_number: str
    previous_status: str
    new_status: str


def _stage_delay_seconds(status: str, settings: Settings) -> int | None:
    delays = {
        "PLACED": settings.order_sim_placed_to_accepted_seconds,
        "ACCEPTED": settings.order_sim_accepted_to_preparing_seconds,
        "PREPARING": settings.order_sim_preparing_to_out_for_delivery_seconds,
        "OUT_FOR_DELIVERY": settings.order_sim_out_for_delivery_to_delivered_seconds,
    }
    return delays.get(status)


def advance_due_orders(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
    batch_limit: int = 50,
) -> list[TransitionRecord]:
    """Advance at most `batch_limit` eligible orders by one lifecycle step atomically."""
    current_time = now or datetime.now(timezone.utc)
    transitions: list[TransitionRecord] = []
    event_payloads: list[dict] = []

    active_statuses = tuple(NEXT_STATUS_MAP.keys())
    stmt = (
        select(Order)
        .where(Order.status.in_(active_statuses))
        .order_by(Order.status_updated_at.asc(), Order.id.asc())
        .limit(batch_limit)
        .with_for_update(skip_locked=True)
    )
    orders = list(session.execute(stmt).scalars().all())

    for order in orders:
        next_info = NEXT_STATUS_MAP.get(order.status)
        delay_seconds = _stage_delay_seconds(order.status, settings)
        if next_info is None or delay_seconds is None:
            continue

        due_at = order.status_updated_at + timedelta(seconds=delay_seconds)
        if current_time < due_at:
            continue

        previous_status = order.status
        new_status, description = next_info
        order.status = new_status
        order.status_updated_at = current_time

        history = OrderStatusHistory(
            order_id=order.id,
            previous_status=previous_status,
            new_status=new_status,
            actor="simulator",
            changed_at=current_time,
            description=description,
        )
        session.add(history)
        session.flush()
        event = record_order_event_in_tx(
            session,
            order=order,
            history=history,
            previous_status=previous_status,
            new_status=new_status,
            actor="simulator",
            occurred_at=current_time,
        )
        event_payloads.append(serialize_order_event(event))
        transitions.append(
            TransitionRecord(
                order_id=str(order.id),
                order_number=order.order_number,
                previous_status=previous_status,
                new_status=new_status,
            )
        )

    if transitions:
        session.commit()
        for payload in event_payloads:
            try:
                order_event_broker.publish_after_commit(payload)
            except Exception as exc:
                logger.warning(
                    "order_event_publish_failed",
                    extra={"extra_fields": {"error_type": type(exc).__name__}},
                )
        delivered_user_ids = {
            order.user_id for order in orders if order.status == "DELIVERED"
        }
        if delivered_user_ids:
            try:
                from app.services.preference_service import sync_preferences_from_orders

                for uid in delivered_user_ids:
                    sync_preferences_from_orders(session, uid, now=current_time)
            except Exception as exc:
                session.rollback()
                logger.warning(
                    "preference_sync_post_delivery_failed",
                    extra={"extra_fields": {"error_type": type(exc).__name__}},
                )
    else:
        session.rollback()

    return transitions


def _run_simulator_tick(
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> list[TransitionRecord]:
    """Execute one synchronous DB simulator tick inside a worker thread."""
    session = session_factory()
    try:
        return advance_due_orders(session, settings)
    finally:
        session.close()


async def run_simulator_loop(
    session_factory: sessionmaker[Session],
    settings: Settings,
    stop_event: asyncio.Event,
) -> None:
    """Periodic background simulator loop cleanly stopped on app shutdown.

    Offloads synchronous SQLAlchemy work to AnyIO's worker threadpool so a busy
    or temporarily exhausted connection pool never blocks the main asyncio loop.
    """
    logger.info(
        "order_simulator_started",
        extra={"extra_fields": {"poll_seconds": settings.order_sim_poll_seconds}},
    )
    while not stop_event.is_set():
        try:
            moved = await anyio.to_thread.run_sync(_run_simulator_tick, session_factory, settings)
            if moved:
                logger.info(
                    "order_simulator_tick",
                    extra={"extra_fields": {"transitions": len(moved)}},
                )
        except Exception as exc:
            logger.exception(
                "order_simulator_error",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.order_sim_poll_seconds)
        except asyncio.TimeoutError:
            continue

    logger.info("order_simulator_stopped")
