"""Pydantic v2 schemas for checkout preview, independent approvals, and order placement."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PreviewOrderRequest(BaseModel):
    """Optional delivery address override for previewing the current active cart."""

    delivery_address: str | None = Field(default=None, min_length=1, max_length=500)


class PreviewItemSummary(BaseModel):
    """Line item captured in an order preview snapshot."""

    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    quantity: int
    unit_price: int
    line_total: int


class ValidationSummary(BaseModel):
    """Structured result of backend policy checks."""

    passed: bool
    status: str
    details: str


class OrderPreviewResponse(BaseModel):
    """Structured preview returned by POST /api/checkout/preview."""

    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[PreviewItemSummary]
    subtotal: int
    delivery_fee: int
    service_fee: int
    final_total: int
    currency: str = "INR"
    delivery_address: str
    eta_minutes: int
    eta_basis: str
    dietary_validation: ValidationSummary
    allergen_validation: ValidationSummary
    saved_default_budget: int | None
    budget_excess_inr: int
    requires_budget_override: bool
    budget_override_approved: bool
    requires_high_value_confirm: bool
    high_value_approved: bool
    high_value_threshold_inr: int


class ApprovalResponse(BaseModel):
    """Response confirming server-side approval recorded against a confirmation ID."""

    confirmation_status: str
    approval_type: str
    approved: bool
    approved_at: datetime
    approved_total: int
    requires_budget_override: bool
    budget_override_approved: bool
    requires_high_value_confirm: bool
    high_value_approved: bool
    ready_to_place: bool


class PlaceOrderRequest(BaseModel):
    """Order placement request requiring the backend-issued confirmation ID.

    Intentionally rejects/ignores any client-supplied approval flags—approvals
    must be recorded server-side through the dedicated approval endpoints.
    """

    confirmation_id: str = Field(min_length=1, max_length=256)
