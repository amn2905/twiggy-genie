"""Pydantic v2 schemas for collaborative group ordering."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import DietType
from app.schemas.catalog import RestaurantSummary
from app.utils.text import normalize_allergen_list

GroupStatus = Literal["OPEN", "LOCKED", "CHECKOUT_PENDING", "PLACED", "CANCELLED", "EXPIRED"]
GroupRole = Literal["HOST", "MEMBER", "GUEST"]


class GroupCreateRequest(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1, max_length=160)
    group_budget_limit: int | None = Field(default=None, gt=0, le=1000000)
    participant_limit: int = Field(default=10, ge=2, le=50)
    ordering_deadline_minutes: int | None = Field(default=60, ge=5, le=1440)
    invite_expires_minutes: int = Field(default=120, ge=5, le=10080)
    invite_usage_limit: int = Field(default=10, ge=1, le=200)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        c = v.strip()
        if not c:
            raise ValueError("Title must not be blank.")
        return c


class GroupInviteCreateRequest(BaseModel):
    expires_minutes: int = Field(default=120, ge=5, le=10080)
    usage_limit: int = Field(default=10, ge=1, le=200)


class GroupInvitePreviewRequest(BaseModel):
    invite_token: str = Field(min_length=8, max_length=256)


class GroupInviteMetadata(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    expires_at: datetime
    revoked_at: datetime | None
    usage_limit: int
    usage_count: int
    created_at: datetime


class GroupInviteIssuedResponse(BaseModel):
    """Raw invite token is returned ONCE at creation/rotation."""

    invite_token: str
    invite: GroupInviteMetadata


class GroupInvitePreviewResponse(BaseModel):
    public_id: str
    title: str
    status: GroupStatus
    restaurant: RestaurantSummary
    participant_count: int
    participant_limit: int
    ordering_deadline: datetime | None
    invite_expires_at: datetime


class GroupJoinRequest(BaseModel):
    invite_token: str = Field(min_length=8, max_length=256)
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    diet: DietType | None = None
    allergens: list[str] | None = Field(default=None, max_length=30)

    @field_validator("allergens")
    @classmethod
    def _norm_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_allergen_list(v) or []


class GroupMemberItemResponse(BaseModel):
    id: uuid.UUID
    member_id: uuid.UUID
    dish_id: str
    dish_name: str
    veg_type: str | None
    jain_friendly: bool | None
    allergens: list[str] | None
    quantity: int
    unit_price: int
    line_total: int
    is_available: bool


class GroupMemberSummary(BaseModel):
    id: uuid.UUID
    display_name: str
    role: GroupRole
    diet: DietType
    allergens: list[str]
    is_current_actor: bool
    joined_at: datetime
    items: list[GroupMemberItemResponse]
    subtotal: int


class GroupPricingBreakdown(BaseModel):
    subtotal: int
    delivery_fee: int
    service_fee: int
    total_amount: int
    currency: str = "INR"
    group_budget_limit: int | None
    host_default_budget: int | None
    budget_exceeded: bool
    budget_excess_inr: int
    requires_high_value_confirm: bool


class GroupOrderDetailResponse(BaseModel):
    id: uuid.UUID
    public_id: str
    title: str
    status: GroupStatus
    restaurant: RestaurantSummary
    participant_limit: int
    ordering_deadline: datetime | None
    invite_expires_at: datetime | None
    locked_at: datetime | None
    placed_order_id: uuid.UUID | None
    placed_order_number: str | None = None
    is_host: bool
    current_member_id: uuid.UUID | None
    members: list[GroupMemberSummary]
    pricing: GroupPricingBreakdown
    invites: list[GroupInviteMetadata]
    created_at: datetime
    updated_at: datetime


class GroupCreatedResponse(BaseModel):
    group: GroupOrderDetailResponse
    invite_token: str
    invite: GroupInviteMetadata


class GroupJoinedResponse(BaseModel):
    group: GroupOrderDetailResponse
    member_id: uuid.UUID
    role: GroupRole
    # Scoped group-only token returned ONCE for guests and members.
    member_token: str | None = None


class GroupItemAddRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    quantity: int = Field(ge=1, le=50)


class GroupItemUpdateRequest(BaseModel):
    quantity: int = Field(ge=1, le=50)


class GroupCheckoutPreviewRequest(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=500)


class GroupCheckoutConfirmRequest(BaseModel):
    confirmation_id: str = Field(min_length=8, max_length=256)


class GroupSummaryListItem(BaseModel):
    id: uuid.UUID
    public_id: str
    title: str
    status: GroupStatus
    restaurant_id: str
    restaurant_name: str
    member_count: int
    participant_limit: int
    subtotal: int
    is_host: bool
    ordering_deadline: datetime | None
    placed_order_id: uuid.UUID | None
    updated_at: datetime
