"""Internal service-to-service endpoints (excluded from public OpenAPI schema)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_internal_service
from app.schemas.auth import InternalResolveTokenRequest, InternalResolveTokenResponse
from app.services.auth_service import build_internal_resolve_response, resolve_mcp_token

router = APIRouter(prefix="/internal/auth", tags=["internal"], include_in_schema=False)


@router.post(
    "/resolve-mcp-token",
    response_model=InternalResolveTokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_internal_service)],
)
def resolve_token_internal(
    payload: InternalResolveTokenRequest,
    db: Session = Depends(get_db),
) -> InternalResolveTokenResponse:
    """Validate an MCP bearer token for the internal MCP server (never returns hashes)."""
    user, token_record = resolve_mcp_token(db, payload.token)
    return build_internal_resolve_response(user, token_record)
