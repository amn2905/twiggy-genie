"""Authenticated JWT-only user preference memory endpoints."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_jwt_user, get_db
from app.models.user import User
from app.schemas.preference import (
    PreferenceCategory,
    PreferenceClearResponse,
    PreferenceCreateRequest,
    PreferenceListResponse,
    PreferenceResponse,
    PreferenceSettingsRequest,
    PreferenceSyncResponse,
    PreferenceUpdateRequest,
)
from app.services.preference_service import (
    clear_user_preferences,
    delete_user_preference,
    list_user_preferences,
    sync_preferences_from_orders,
    update_learning_setting,
    update_user_preference,
    upsert_explicit_preference,
)

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


@router.get("", response_model=PreferenceListResponse, status_code=status.HTTP_200_OK)
def get_preferences(
    include_inactive: bool = Query(default=False),
    category: PreferenceCategory | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> PreferenceListResponse:
    """List saved preferences belonging strictly to the authenticated user."""
    learning_enabled, rows = list_user_preferences(
        db,
        user,
        include_inactive=include_inactive,
        category=category,
        limit=limit,
    )
    return PreferenceListResponse(
        learning_enabled=learning_enabled,
        preferences=[PreferenceResponse.model_validate(r) for r in rows],
        total=len(rows),
    )


@router.post("", response_model=PreferenceResponse, status_code=status.HTTP_201_CREATED)
def create_or_upsert_preference(
    payload: PreferenceCreateRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> PreferenceResponse:
    """Create or update an explicit user-owned preference (takes precedence over inferred)."""
    pref = upsert_explicit_preference(db, user, payload)
    return PreferenceResponse.model_validate(pref)


@router.patch("/settings", status_code=status.HTTP_200_OK)
def patch_preference_settings(
    payload: PreferenceSettingsRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Enable or disable automatic order-history preference learning for the user."""
    enabled = update_learning_setting(db, user, learning_enabled=payload.learning_enabled)
    return {"learning_enabled": enabled}


@router.post("/sync", response_model=PreferenceSyncResponse, status_code=status.HTTP_200_OK)
def sync_preferences(
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> PreferenceSyncResponse:
    """Analyze completed (DELIVERED) order history idempotently to refresh learned preferences."""
    return sync_preferences_from_orders(db, user.id)


@router.patch("/{preference_id}", response_model=PreferenceResponse, status_code=status.HTTP_200_OK)
def patch_preference(
    preference_id: uuid.UUID,
    payload: PreferenceUpdateRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> PreferenceResponse:
    """Update a user-owned preference and promote its source to explicit."""
    pref = update_user_preference(db, user, preference_id, payload)
    return PreferenceResponse.model_validate(pref)


@router.delete("/{preference_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_preference(
    preference_id: uuid.UUID,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a single user-owned preference."""
    delete_user_preference(db, user, preference_id)


@router.delete("", response_model=PreferenceClearResponse, status_code=status.HTTP_200_OK)
def clear_preferences(
    scope: Literal["learned", "all"] = Query(default="learned"),
    category: PreferenceCategory | None = Query(default=None),
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> PreferenceClearResponse:
    """Clear learned (or all) preferences strictly for the authenticated user."""
    return clear_user_preferences(db, user, scope=scope, category=category)
