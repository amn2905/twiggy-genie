"""Typed output schemas for add_to_cart and view_cart tools."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.restaurant import RestaurantItem


class CartLineItem(BaseModel):
    cart_item_id: str
    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    is_allergen_data_known: bool
    is_diet_data_known: bool
    is_available: bool
    quantity: int
    unit_price_inr: int
    item_total_inr: int


class CartOutput(BaseModel):
    cart_id: str | None
    status: str
    restaurant: RestaurantItem | None
    items: list[CartLineItem]
    subtotal_inr: int
    delivery_fee_inr: int
    service_fee_inr: int
    final_total_inr: int
    currency: str = "INR"
    estimated_eta_minutes: int | None = None
    eta_basis: str | None = None
    saved_default_budget_inr: int | None = None
    requires_budget_override: bool
    budget_excess_inr: int
    requires_high_value_confirm: bool
    updated_at: datetime | None = None
