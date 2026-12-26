"""Reusable FastAPI authentication, authorization, and database dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import (
    MCP_TOKEN_PREFIX,
    constant_time_equals,
    decode_access_token,
)
from app.database.session import get_db
from app.models.user import User
from app.services.auth_service import get_user_with_profile, is_jwt_revoked, resolve_mcp_token

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class JwtAuthContext:
    """Verified JWT session context (supports genuine logout via jti revocation)."""

    user: User
    jti: str
    expires_at: datetime


def _authenticate_jwt(
    raw_token: str, db: Session, settings: Settings
) -> JwtAuthContext:
    if not settings.jwt_secret_key or len(settings.jwt_secret_key) < 16:
        raise AppError(
            "Authentication service is not properly configured.",
            code="AUTH_NOT_CONFIGURED",
            status_code=503,
        )
    try:
        claims = decode_access_token(
            raw_token,
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError("Access token has expired.", code="TOKEN_EXPIRED", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError("Invalid access token.", code="INVALID_TOKEN", status_code=401) from exc

    jti = str(claims["jti"])
    if is_jwt_revoked(db, jti):
        raise AppError("Access token has been revoked.", code="TOKEN_REVOKED", status_code=401)

    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AppError("Invalid access token subject.", code="INVALID_TOKEN", status_code=401) from exc

    user = get_user_with_profile(db, user_id)
    if not user.is_active:
        raise AppError("This account is inactive.", code="ACCOUNT_INACTIVE", status_code=403)

    expires_at = datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc)
    return JwtAuthContext(user=user, jti=jti, expires_at=expires_at)


def get_current_jwt_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JwtAuthContext:
    """Require a valid, unrevoked JWT access token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)
    if credentials.credentials.startswith(MCP_TOKEN_PREFIX):
        raise AppError(
            "This endpoint requires a user session JWT, not an MCP bearer token.",
            code="JWT_REQUIRED",
            status_code=403,
        )
    return _authenticate_jwt(credentials.credentials, db, settings)


def get_current_jwt_user(
    ctx: JwtAuthContext = Depends(get_current_jwt_context),
) -> User:
    """Convenience dependency returning the user authenticated by a session JWT."""
    return ctx.user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Authenticate either a session JWT or an active scoped MCP bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)

    raw_token = credentials.credentials.strip()
    if raw_token.startswith(MCP_TOKEN_PREFIX):
        user, _token_record = resolve_mcp_token(db, raw_token)
        return user
    return _authenticate_jwt(raw_token, db, settings).user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    """Return authenticated user if Bearer header is supplied, else None."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    raw_token = credentials.credentials.strip()
    if raw_token.startswith(MCP_TOKEN_PREFIX):
        user, _token_record = resolve_mcp_token(db, raw_token)
        return user
    return _authenticate_jwt(raw_token, db, settings).user


def require_internal_service(
    x_internal_service_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Fail-closed constant-time authentication for internal service endpoints."""
    configured = settings.internal_service_secret
    if not configured or len(configured) < 16:
        raise AppError(
            "Internal service authentication is not configured.",
            code="INTERNAL_AUTH_NOT_CONFIGURED",
            status_code=503,
        )
    if not x_internal_service_secret or not constant_time_equals(
        configured, x_internal_service_secret
    ):
        raise AppError(
            "Invalid internal service credentials.",
            code="INVALID_INTERNAL_CREDENTIALS",
            status_code=401,
        )


def require_user_or_mcp_scope(required_scope: str):
    """Authenticate a session JWT or an MCP token that explicitly grants required_scope."""

    def _dependency(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_settings),
    ) -> User:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)

        raw_token = credentials.credentials.strip()
        if raw_token.startswith(MCP_TOKEN_PREFIX):
            user, token_record = resolve_mcp_token(db, raw_token)
            scopes = set(token_record.scopes or [])
            if required_scope not in scopes:
                raise AppError(
                    f"MCP token is missing required scope '{required_scope}'.",
                    code="INSUFFICIENT_SCOPE",
                    status_code=403,
                    details={"required_scope": required_scope},
                )
            return user
        return _authenticate_jwt(raw_token, db, settings).user

    return _dependency


__all__ = [
    "get_db",
    "JwtAuthContext",
    "get_current_jwt_context",
    "get_current_jwt_user",
    "get_current_user",
    "get_optional_current_user",
    "require_user_or_mcp_scope",
    "require_internal_service",
]
