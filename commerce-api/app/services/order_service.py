"""Order retrieval, lifecycle transition constants, and cancellation service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.models.order import Order, OrderStatusHistory
from app.services.order_events import (
    order_event_broker,
    record_order_event_in_tx,
    serialize_order_event,
)
from app.schemas.order import (
    OrderDetailResponse,
    OrderItemResponse,
    OrderStatusHistoryResponse,
    OrderSummaryResponse,
)
from app.utils.text import sanitize_untrusted_text

# Default cancellation policy: allowed before OUT_FOR_DELIVERY.
CANCELLABLE_STATUSES = frozenset({"PLACED", "ACCEPTED", "PREPARING"})

TERMINAL_STATUSES = frozenset({"DELIVERED", "CANCELLED"})


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def serialize_order_summary(order: Order) -> OrderSummaryResponse:
    return OrderSummaryResponse(
        id=order.id,
        order_number=order.order_number,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        status=order.status,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        service_fee=order.service_fee,
        total_amount=order.total_amount,
        delivery_address=order.delivery_address,
        eta_minutes=order.eta_minutes,
        estimated_delivery_time=order.estimated_delivery_time,
        budget_override_used=order.budget_override_used,
        high_value_confirmed=order.high_value_confirmed,
        cancelled_at=order.cancelled_at,
        cancellation_reason=order.cancellation_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        status_updated_at=order.status_updated_at,
    )


def serialize_order_detail(order: Order) -> OrderDetailResponse:
    summary = serialize_order_summary(order)
    sorted_history = sorted(order.status_history, key=lambda h: (h.changed_at, str(h.id)))
    sorted_items = sorted(order.items, key=lambda i: (i.dish_id, str(i.id)))
    return OrderDetailResponse(
        **summary.model_dump(),
        items=[OrderItemResponse.model_validate(item) for item in sorted_items],
        status_history=[OrderStatusHistoryResponse.model_validate(h) for h in sorted_history],
    )


def list_user_orders(session: Session, user_id: uuid.UUID) -> list[Order]:
    stmt = (
        select(Order)
        .options(joinedload(Order.restaurant))
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
    )
    return list(session.execute(stmt).unique().scalars().all())


def get_user_order(session: Session, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    stmt = (
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items),
            joinedload(Order.status_history),
        )
        .where(Order.id == order_id, Order.user_id == user_id)
    )
    order = session.execute(stmt).unique().scalar_one_or_none()
    if order is None:
        raise AppError("Order not found.", code="ORDER_NOT_FOUND", status_code=404)
    return order


def cancel_user_order(
    session: Session,
    user_id: uuid.UUID,
    order_id: uuid.UUID,
    *,
    reason: str | None = None,
) -> Order:
    """Cancel a user-owned order if it has not yet gone OUT_FOR_DELIVERY."""
    order = session.execute(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise AppError("Order not found.", code="ORDER_NOT_FOUND", status_code=404)

    if order.status == "CANCELLED":
        raise AppError(
            "Order is already cancelled.",
            code="ORDER_ALREADY_CANCELLED",
            status_code=409,
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise AppError(
            f"Orders in status '{order.status}' cannot be cancelled.",
            code="ORDER_NOT_CANCELLABLE",
            status_code=409,
            details={"current_status": order.status, "cancellable_statuses": sorted(CANCELLABLE_STATUSES)},
        )

    now = _utc_now()
    previous = order.status
    cleaned_reason = sanitize_untrusted_text(reason) if reason else "Cancelled by user."

    order.status = "CANCELLED"
    order.status_updated_at = now
    order.cancelled_at = now
    order.cancellation_reason = cleaned_reason

    history = OrderStatusHistory(
        order_id=order.id,
        previous_status=previous,
        new_status="CANCELLED",
        actor="user",
        changed_at=now,
        description=cleaned_reason,
    )
    session.add(history)
    session.flush()
    event = record_order_event_in_tx(
        session,
        order=order,
        history=history,
        previous_status=previous,
        new_status="CANCELLED",
        actor="user",
        message="Your order has been cancelled.",
        occurred_at=now,
    )
    event_payload = serialize_order_event(event)
    session.commit()
    order_event_broker.publish_after_commit(event_payload)
    return get_user_order(session, user_id, order_id)
