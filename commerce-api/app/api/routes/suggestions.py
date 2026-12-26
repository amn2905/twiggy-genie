"""Contextual time-of-day and weather-aware recommendation route."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user_or_mcp_scope
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.user import User
from app.services.suggestions_service import build_contextual_suggestions

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])


@router.get("", status_code=status.HTTP_200_OK)
def get_suggestions(
    max_budget: int | None = Query(default=None, gt=0, le=1000000),
    limit: int = Query(default=8, ge=1, le=20),
    user: User = Depends(require_user_or_mcp_scope("mcp:read")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return guardrail-verified dishes softly ranked by local meal period and city weather."""
    if user.profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)
    return build_contextual_suggestions(
        db,
        user.profile,
        settings,
        max_budget=max_budget,
        limit=limit,
    )
