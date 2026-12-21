"""Competition automated evaluation-token endpoint (POST /api/eval/token)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_eval_user_and_token

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
def create_evaluation_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvalTokenResponse:
    """Create a fresh isolated user/profile and return one MCP-compatible bearer token."""
    raw_token = create_eval_user_and_token(db, payload, settings)
    return EvalTokenResponse(token=raw_token)
