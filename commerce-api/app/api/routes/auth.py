"""User authentication and MCP bearer-token management routes."""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    JwtAuthContext,
    get_current_jwt_context,
    get_current_jwt_user,
    get_db,
)
from app.core.config import Settings, get_settings
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    GoogleLoginRequest,
    LoginRequest,
    LogoutResponse,
    McpTokenCreateRequest,
    McpTokenIssuedResponse,
    McpTokenMetadata,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    authenticate_with_google,
    issue_mcp_token,
    list_mcp_tokens,
    register_user,
    revoke_jwt_token,
    revoke_mcp_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookies(response: Response, access_token: str, settings: Settings) -> None:
    if not settings.cookie_auth_enabled:
        return
    max_age = settings.jwt_access_token_expire_minutes * 60
    csrf_token = secrets.token_urlsafe(24)
    response.set_cookie(
        key=settings.cookie_access_name,
        value=access_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        path="/",
    )
    response.set_cookie(
        key=settings.cookie_csrf_name,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.cookie_access_name, path="/")
    response.delete_cookie(key=settings.cookie_csrf_name, path="/")


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    """Register a new user + dietary profile in one transaction and issue a JWT + HttpOnly cookie."""
    user, access_token, expires_at = register_user(db, payload, settings)
    _set_auth_cookies(response, access_token, settings)
    return AuthTokenResponse(
        access_token=access_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=AuthTokenResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    """Authenticate an existing user with Argon2id and return a JWT + HttpOnly cookie."""
    user, access_token, expires_at = authenticate_user(db, payload, settings)
    _set_auth_cookies(response, access_token, settings)
    return AuthTokenResponse(
        access_token=access_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
    )


@router.post("/google", response_model=AuthTokenResponse, status_code=status.HTTP_200_OK)
def google_login(
    payload: GoogleLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    """Authenticate or register via a verified Google Identity Services ID token."""
    user, access_token, expires_at = authenticate_with_google(db, payload.credential, settings)
    _set_auth_cookies(response, access_token, settings)
    return AuthTokenResponse(
        access_token=access_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=LogoutResponse, status_code=status.HTTP_200_OK)
def logout(
    response: Response,
    ctx: JwtAuthContext = Depends(get_current_jwt_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    """Revoke the current JWT jti server-side and clear auth/CSRF cookies."""
    revoked_at = revoke_jwt_token(
        db,
        user_id=ctx.user.id,
        jti=ctx.jti,
        expires_at=ctx.expires_at,
    )
    _clear_auth_cookies(response, settings)
    return LogoutResponse(revoked_at=revoked_at)


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(user: User = Depends(get_current_jwt_user)) -> UserResponse:
    """Return the authenticated user's account and dietary profile."""
    return UserResponse.model_validate(user)


@router.post(
    "/mcp-tokens",
    response_model=McpTokenIssuedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_mcp_token(
    payload: McpTokenCreateRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> McpTokenIssuedResponse:
    """Issue a scoped opaque MCP bearer token (raw secret returned ONCE)."""
    raw_token, record = issue_mcp_token(db, user, payload, settings)
    return McpTokenIssuedResponse(
        token=raw_token,
        metadata=McpTokenMetadata.model_validate(record),
    )


@router.get("/mcp-tokens", response_model=list[McpTokenMetadata], status_code=status.HTTP_200_OK)
def get_mcp_tokens(
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> list[McpTokenMetadata]:
    """List non-secret metadata for the authenticated user's MCP bearer tokens."""
    records = list_mcp_tokens(db, user.id)
    return [McpTokenMetadata.model_validate(rec) for rec in records]


@router.delete(
    "/mcp-tokens/{token_id}",
    response_model=McpTokenMetadata,
    status_code=status.HTTP_200_OK,
)
def delete_mcp_token(
    token_id: uuid.UUID,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> McpTokenMetadata:
    """Revoke a user-owned MCP bearer token."""
    record = revoke_mcp_token(db, user.id, token_id)
    return McpTokenMetadata.model_validate(record)
