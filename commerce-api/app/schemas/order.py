"""Pydantic v2 schemas for orders, immutable items, status history, and cancellation."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrderItemResponse(BaseModel):
    """Immutable dish snapshot stored on an order."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dish_id: str
    dish_name_snapshot: str
    veg_type_snapshot: str | None
    jain_friendly_snapshot: bool | None
    allergens_snapshot: list[str] | None
    quantity: int
    unit_price: int
    total_price: int


class OrderStatusHistoryResponse(BaseModel):
    """Immutable lifecycle transition audit entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    previous_status: str | None
    new_status: str
    actor: str
    changed_at: datetime
    description: str | None


class OrderSummaryResponse(BaseModel):
    """Order summary returned in GET /api/orders."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_number: str
    restaurant_id: str
    restaurant_name: str
    status: str
    subtotal: int
    delivery_fee: int
    service_fee: int
    total_amount: int
    delivery_address: str
    eta_minutes: int | None
    estimated_delivery_time: datetime | None
    budget_override_used: bool
    high_value_confirmed: bool
    cancelled_at: datetime | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    status_updated_at: datetime


class OrderDetailResponse(OrderSummaryResponse):
    """Full order view including immutable items and status transition history."""

    items: list[OrderItemResponse]
    status_history: list[OrderStatusHistoryResponse]


class CancelOrderRequest(BaseModel):
    """Optional user-provided reason when cancelling an order."""

    reason: str | None = Field(default=None, max_length=300)
