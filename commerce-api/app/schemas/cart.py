"""Pydantic v2 schemas for user-scoped shopping cart endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.catalog import RestaurantSummary


class CartItemAddRequest(BaseModel):
    """Add a dish (or increment quantity) in the active cart."""

    dish_id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdateRequest(BaseModel):
    """Set the absolute quantity of an existing cart item."""

    quantity: int = Field(ge=1, le=50)


class CartItemResponse(BaseModel):
    """Cart line item with authoritative live dish pricing and safety flags."""

    id: uuid.UUID
    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    is_allergen_data_known: bool
    is_diet_data_known: bool
    is_available: bool
    quantity: int
    unit_price: int
    line_total: int


class PriceBreakdown(BaseModel):
    """Server-authoritative fee and payable total calculation (integer rupees)."""

    subtotal: int
    delivery_fee: int
    service_fee: int
    total_amount: int
    currency: str = "INR"


class CartResponse(BaseModel):
    """Complete active cart view including policy warnings (budget / high-value)."""

    id: uuid.UUID | None
    status: str
    restaurant: RestaurantSummary | None
    items: list[CartItemResponse]
    pricing: PriceBreakdown
    estimated_eta_minutes: int | None
    eta_basis: str | None
    saved_default_budget: int | None
    requires_budget_override: bool
    budget_excess_inr: int
    requires_high_value_confirm: bool
    updated_at: datetime | None
