"""User-scoped order tracking, history, and cancellation routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user_or_mcp_scope
from app.models.user import User
from app.schemas.order import CancelOrderRequest, OrderDetailResponse, OrderSummaryResponse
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
