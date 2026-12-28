"""Pydantic v2 schemas for authentication, user profiles, MCP tokens, and eval tokens."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.utils.text import normalize_allergen_list

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]
LanguagePreference = Literal["auto", "en", "hi", "hinglish"]


class ProfileResponse(BaseModel):
    """User dietary profile, safety restrictions, and delivery settings."""

    model_config = ConfigDict(from_attributes=True)

    phone: str | None
    default_address: str | None
    city: str | None
    lat: float | None
    lng: float | None
    diet: DietType
    allergens: list[str]
    default_budget: int | None
    preferred_language: LanguagePreference = "auto"
    preference_learning_enabled: bool = True
    updated_at: datetime


class UserResponse(BaseModel):
    """Authenticated user account + profile view (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: EmailStr
    is_active: bool
    created_at: datetime
    profile: ProfileResponse


class RegisterRequest(BaseModel):
    """User signup payload creating both user and profile atomically."""

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, min_length=1, max_length=64)
    delivery_address: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=30)
    default_budget: int | None = Field(default=None, gt=0, le=1000000)
    preferred_language: LanguagePreference = "auto"

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name must not be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("allergens")
    @classmethod
    def _normalize_allergens(cls, value: list[str]) -> list[str]:
        return normalize_allergen_list(value) or []


class LoginRequest(BaseModel):
    """Email + password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class GoogleLoginRequest(BaseModel):
    """Google Identity Services ID token payload."""

    credential: str = Field(min_length=1, max_length=4096)

    @field_validator("credential")
    @classmethod
    def _strip_credential(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Google credential must not be blank.")
        return cleaned


class AuthTokenResponse(BaseModel):
    """JWT access token response returned on register/login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserResponse


class LogoutResponse(BaseModel):
    """Confirmation that the current JWT jti has been revoked."""

    status: Literal["logged_out"] = "logged_out"
    revoked_at: datetime


class ProfileUpdateRequest(BaseModel):
    """Partial update schema for GET/PATCH /api/profile."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    default_address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, min_length=1, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: DietType | None = None
    allergens: list[str] | None = Field(default=None, max_length=30)
    default_budget: int | None = Field(default=None, gt=0, le=1000000)
    preferred_language: LanguagePreference | None = None

    @field_validator("name")
    @classmethod
    def _strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name must not be blank.")
        return cleaned

    @field_validator("allergens")
    @classmethod
    def _normalize_optional_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_allergen_list(value) or []


class McpTokenCreateRequest(BaseModel):
    """Create a revocable scoped MCP bearer token."""

    label: str = Field(min_length=1, max_length=100)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)
    expires_in_minutes: int | None = Field(default=None, ge=1, le=1440)
    scopes: list[Literal["mcp:read", "mcp:order"]] = Field(
        default_factory=lambda: ["mcp:read", "mcp:order"]
    )

    @field_validator("label")
    @classmethod
    def _strip_label(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Label must not be blank.")
        return cleaned


class McpTokenMetadata(BaseModel):
    """Non-secret MCP token record (never exposes raw token or hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    token_prefix: str
    scopes: list[str]
    expires_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class McpTokenIssuedResponse(BaseModel):
    """Returned ONCE when an MCP bearer token is created."""

    token: str
    metadata: McpTokenMetadata


class InternalResolveTokenRequest(BaseModel):
    """Internal MCP-server request body for bearer token introspection."""

    token: str = Field(min_length=1, max_length=256)


class InternalResolveTokenResponse(BaseModel):
    """Resolved user identity and dietary profile (never exposes token hashes)."""

    user_id: uuid.UUID
    email: EmailStr
    name: str
    scopes: list[str]
    diet: DietType
    allergens: list[str]
    city: str | None
    default_budget: int | None
    default_address: str | None
    preferred_language: LanguagePreference = "auto"
    lat: float | None
    lng: float | None


class EvalTokenRequest(BaseModel):
    """Official competition evaluation-token creation contract."""

    diet: DietType
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(min_length=1, max_length=64)
    budget: int | None = Field(default=None, gt=0, le=1000000)

    @field_validator("city")
    @classmethod
    def _strip_city(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("City must not be blank.")
        return cleaned

    @field_validator("allergens")
    @classmethod
    def _normalize_allergens(cls, value: list[str]) -> list[str]:
        return normalize_allergen_list(value) or []


class EvalTokenResponse(BaseModel):
    """Exact required response shape for POST /api/eval/token."""

    token: str
