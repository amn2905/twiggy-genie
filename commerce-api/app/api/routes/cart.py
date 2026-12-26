"""Authenticated user-scoped shopping cart routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user_or_mcp_scope
from app.core.config import Settings, get_settings
from app.models.user import User
from app.schemas.cart import CartItemAddRequest, CartItemUpdateRequest, CartResponse
from app.services.cart_service import (
    add_item_to_cart,
    build_cart_response,
    clear_cart,
    remove_cart_item,
    update_cart_item,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse, status_code=status.HTTP_200_OK)
def get_cart(
    user: User = Depends(require_user_or_mcp_scope("mcp:read")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CartResponse:
    """Return the authenticated user's active cart and price breakdown."""
    return build_cart_response(db, user, settings)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartItemAddRequest,
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CartResponse:
    """Validate guardrails and add a dish to the authenticated user's active cart."""
    return add_item_to_cart(db, user, payload.dish_id, payload.quantity, settings)


@router.patch("/items/{item_id}", response_model=CartResponse, status_code=status.HTTP_200_OK)
def patch_cart_item(
    item_id: uuid.UUID,
    payload: CartItemUpdateRequest,
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CartResponse:
    """Update item quantity after revalidating guardrails."""
    return update_cart_item(db, user, item_id, payload.quantity, settings)


@router.delete("/items/{item_id}", response_model=CartResponse, status_code=status.HTTP_200_OK)
def delete_cart_item(
    item_id: uuid.UUID,
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CartResponse:
    """Remove a single item from the authenticated user's active cart."""
    return remove_cart_item(db, user, item_id, settings)


@router.delete("", response_model=CartResponse, status_code=status.HTTP_200_OK)
def empty_cart(
    user: User = Depends(require_user_or_mcp_scope("mcp:order")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CartResponse:
    """Clear all items from the authenticated user's active cart."""
    return clear_cart(db, user, settings)
