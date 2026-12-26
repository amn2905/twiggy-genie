"""Checkout preview, independent approval, and order placement routes."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Path, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user_or_mcp_scope
from app.core.config import Settings, get_settings
from app.models.user import User
from app.schemas.checkout import (
    ApprovalResponse,
    OrderPreviewResponse,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from app.schemas.order import OrderDetailResponse
from app.services.checkout_service import (
    approve_budget_override,
    approve_high_value_order,
    create_order_preview,
    place_order,
)
from app.services.order_service import serialize_order_detail

router = APIRouter(prefix="/api/checkout", tags=["checkout"])


@router.post("/preview", response_model=OrderPreviewResponse, status_code=status.HTTP_201_CREATED)
def preview_checkout(
    payload: PreviewOrderRequest | None = Body(default=None),
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderPreviewResponse:
    """Revalidate active cart and issue a single-use expiring confirmation ID."""
    address = payload.delivery_address if payload else None
    return create_order_preview(db, user, settings, delivery_address=address)


@router.post(
    "/confirmations/{confirmation_id}/approve-budget-override",
    response_model=ApprovalResponse,
    status_code=status.HTTP_200_OK,
)
def approve_budget_override_route(
    confirmation_id: str = Path(..., min_length=1, max_length=256),
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApprovalResponse:
    """Record explicit server-side approval to exceed the saved default budget once."""
    return approve_budget_override(db, user, confirmation_id, settings)


@router.post(
    "/confirmations/{confirmation_id}/approve-high-value",
    response_model=ApprovalResponse,
    status_code=status.HTTP_200_OK,
)
def approve_high_value_route(
    confirmation_id: str = Path(..., min_length=1, max_length=256),
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApprovalResponse:
    """Record independent explicit confirmation for orders exceeding ₹2,000."""
    return approve_high_value_order(db, user, confirmation_id, settings)


@router.post("/place-order", response_model=OrderDetailResponse, status_code=status.HTTP_201_CREATED)
def place_order_route(
    payload: PlaceOrderRequest,
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderDetailResponse:
    """Atomically verify confirmation ID, guardrails, and approvals, then create order."""
    order = place_order(db, user, payload.confirmation_id, settings)
    return serialize_order_detail(order)
