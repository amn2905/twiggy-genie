"""Pydantic v2 schemas for Genie Agent conversations and chat streaming."""

from __future__ import annotations

import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatStreamRequest(BaseModel):
    """POST /api/genie/chat/stream request payload (identity comes from JWT only)."""

    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=10000)
    client_request_id: str | None = Field(default=None, max_length=64)
    language_preference: Literal["auto", "en", "hi", "hinglish"] | None = None
    input_mode: Literal["text", "voice"] = "text"
    stt_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    original_transcript: str | None = Field(default=None, max_length=2000)


ResponseType = Literal[
    "text",
    "restaurant_list",
    "menu",
    "dish_detail",
    "cart_summary",
    "order_preview",
    "order_placed",
    "order_tracking",
    "order_cancelled",
    "clarification",
    "error",
]


class StructuredRestaurant(BaseModel):
    id: str
    name: str
    cuisine: str = ""
    city: str | None = None
    rating: float | None = None
    is_open: bool | None = None
    price_band: int | None = None
    estimated_eta_minutes: int | None = None
    description: str | None = None


class StructuredDish(BaseModel):
    id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    name: str
    price_inr: int | None = None
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    jain_friendly: bool | None = None
    spice_level: int | None = None
    allergens: list[str] | None = None
    prep_minutes: int | None = None
    rating: float | None = None
    is_available: bool | None = None
    ingredients: list[str] | None = None


class StructuredCartItem(BaseModel):
    cart_item_id: str
    dish_id: str
    dish_name: str
    quantity: int
    unit_price_inr: int
    line_total_inr: int
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    jain_friendly: bool | None = None
    allergens: list[str] | None = None
    is_available: bool | None = None


class StructuredCart(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[StructuredCartItem] = Field(default_factory=list)
    subtotal_inr: int = 0
    delivery_fee_inr: int = 0
    service_fee_inr: int = 0
    final_total_inr: int = 0
    estimated_eta_minutes: int | None = None
    saved_default_budget_inr: int | None = None
    requires_budget_override: bool = False
    requires_high_value_confirm: bool = False


class StructuredOrder(BaseModel):
    order_id: str | None = None
    order_number: str | None = None
    restaurant_name: str | None = None
    status: str | None = None
    total_inr: int | None = None
    eta_minutes: int | None = None
    delivery_address: str | None = None


class SuggestedAction(BaseModel):
    label: str
    action_type: Literal[
        "add_to_cart",
        "navigate_restaurant",
        "navigate_order",
        "preview_order",
        "send_message",
    ]
    payload: dict = Field(default_factory=dict)


class GenieStructuredResponse(BaseModel):
    """Typed customer-facing response payload emitted alongside SSE completion."""

    response_type: ResponseType = "text"
    message: str
    speech_text: str
    response_language: Literal["en", "hi", "hinglish"] = "en"
    structured_data: dict = Field(default_factory=dict)
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: str
    state: str
    created_at: datetime
    updated_at: datetime


class MessageItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    message_metadata: dict
    created_at: datetime


class ToolEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tool_name: str
    input_summary: dict
    output_summary: dict
    execution_status: str
    execution_time_ms: int
    created_at: datetime


class PendingActionSummary(BaseModel):
    """Safe frontend-facing summary of a pending order action (no raw confirmation_id)."""

    confirmation_reference: str
    approval_state: str
    preview_summary: dict
    expires_at: datetime


class ConversationDetail(ConversationSummary):
    context_json: dict
    messages: list[MessageItem]
    tool_events: list[ToolEventItem]
    pending_action: PendingActionSummary | None = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
