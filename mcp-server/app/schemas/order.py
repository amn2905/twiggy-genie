"""Typed output schemas for preview_order, place_order, track_order, and cancel_order."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ValidationInfo


class PreviewLineItem(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    quantity: int
    unit_price_inr: int
    line_total_inr: int


class PreviewOrderOutput(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[PreviewLineItem]
    subtotal_inr: int
    delivery_fee_inr: int
    service_fee_inr: int
    final_total_inr: int
    currency: str = "INR"
    delivery_address: str
    eta_minutes: int
    eta_basis: str
    dietary_validation: ValidationInfo
    allergen_validation: ValidationInfo
    saved_default_budget_inr: int | None
    budget_excess_inr: int
    requires_budget_override: bool
    budget_override_approved: bool
    requires_high_value_confirm: bool
    high_value_approved: bool
    high_value_threshold_inr: int
    required_next_steps: list[str]


class OrderLineItem(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    quantity: int
    unit_price_inr: int
    total_price_inr: int


class OrderStatusEvent(BaseModel):
    previous_status: str | None
    new_status: str
    actor: str
    changed_at: datetime
    description: str | None


class PlaceOrderOutput(BaseModel):
    order_id: str
    order_number: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLineItem]
    subtotal_inr: int
    delivery_fee_inr: int
    service_fee_inr: int
    total_payable_inr: int
    currency: str = "INR"
    status: str
    eta_minutes: int | None
    estimated_delivery_time: datetime | None
    delivery_address: str
    budget_override_used: bool
    high_value_confirmed: bool


class TrackOrderOutput(BaseModel):
    order_id: str
    order_number: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLineItem]
    current_status: str
    status_history: list[OrderStatusEvent]
    subtotal_inr: int
    delivery_fee_inr: int
    service_fee_inr: int
    total_payable_inr: int
    currency: str = "INR"
    eta_minutes: int | None
    estimated_delivery_time: datetime | None
    delivery_address: str
    cancelled_at: datetime | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    status_updated_at: datetime


class CancelOrderOutput(BaseModel):
    order_id: str
    order_number: str
    restaurant_id: str
    restaurant_name: str
    status: str
    cancelled_at: datetime | None
    cancellation_reason: str | None
    status_history: list[OrderStatusEvent]
