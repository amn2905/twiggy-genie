"""User profile management routes (GET /api/profile, PATCH /api/profile)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.auth import ProfileUpdateRequest, UserResponse
from app.services.auth_service import update_user_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_profile(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's account and dietary/allergen profile."""
    return UserResponse.model_validate(user)


@router.patch("", response_model=UserResponse, status_code=status.HTTP_200_OK)
def patch_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update the authenticated user's profile; changes apply immediately to guardrails."""
    update_user_profile(db, user, payload)
    return UserResponse.model_validate(user)
