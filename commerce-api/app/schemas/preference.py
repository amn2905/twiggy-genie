"""Pydantic v2 schemas for user preference memory endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PreferenceCategory = Literal[
    "preferred_cuisine",
    "frequent_dish",
    "preferred_restaurant",
    "typical_spending",
    "preferred_portion",
    "preferred_spice",
    "preferred_time",
    "explicit_preference",
    "disliked_item",
    "avoided_restaurant",
]

PreferenceSource = Literal["explicit", "order_history", "inferred"]


class PreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: PreferenceCategory
    value: dict[str, Any]
    source: PreferenceSource
    confidence: float
    evidence_count: int
    evidence_summary: str | None = None
    is_active: bool
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PreferenceListResponse(BaseModel):
    learning_enabled: bool
    preferences: list[PreferenceResponse]
    total: int
    note: str = (
        "Preferences are soft guidance only and never override dietary restrictions, "
        "allergen checks, saved default budgets, high-value approvals, or confirmation gates."
    )


class PreferenceCreateRequest(BaseModel):
    category: PreferenceCategory
    value: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("value")
    @classmethod
    def _validate_value_not_empty(cls, v: dict[str, Any]) -> dict[str, Any]:
        if not v:
            raise ValueError("Preference value must contain at least one field.")
        if len(str(v)) > 1000:
            raise ValueError("Preference value is too large.")
        return v


class PreferenceUpdateRequest(BaseModel):
    value: dict[str, Any] | None = None
    is_active: bool | None = None

    @field_validator("value")
    @classmethod
    def _validate_optional_value(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None:
            if not v:
                raise ValueError("Preference value must not be empty.")
            if len(str(v)) > 1000:
                raise ValueError("Preference value is too large.")
        return v


class PreferenceSettingsRequest(BaseModel):
    learning_enabled: bool


class PreferenceSyncResponse(BaseModel):
    learning_enabled: bool
    analyzed_completed_orders: int
    created_or_updated: int
    skipped_explicit_overrides: int
    preferences: list[PreferenceResponse]


class PreferenceClearResponse(BaseModel):
    scope: Literal["learned", "all"]
    deleted_count: int
    remaining_count: int
