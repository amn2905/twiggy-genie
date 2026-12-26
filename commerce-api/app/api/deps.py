"""Reusable FastAPI authentication, authorization, and database dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Header, Request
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


_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _extract_cookie_jwt_with_csrf(request: Request, settings: Settings) -> str | None:
    if not settings.cookie_auth_enabled:
        return None
    cookie_jwt = request.cookies.get(settings.cookie_access_name, "").strip()
    if not cookie_jwt:
        return None
    if request.method.upper() in _UNSAFE_METHODS:
        csrf_cookie = request.cookies.get(settings.cookie_csrf_name, "").strip()
        csrf_header = request.headers.get("X-CSRF-Token", "").strip()
        if not csrf_cookie or not csrf_header or not constant_time_equals(csrf_cookie, csrf_header):
            raise AppError(
                "Missing or invalid CSRF token for cookie-authenticated request.",
                code="CSRF_VALIDATION_FAILED",
                status_code=403,
            )
    return cookie_jwt


def get_current_jwt_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JwtAuthContext:
    """Require a valid, unrevoked JWT access token (Bearer header or HttpOnly cookie + CSRF)."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        if credentials.credentials.startswith(MCP_TOKEN_PREFIX):
            raise AppError(
                "This endpoint requires a user session JWT, not an MCP bearer token.",
                code="JWT_REQUIRED",
                status_code=403,
            )
        return _authenticate_jwt(credentials.credentials, db, settings)
    cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
    if cookie_jwt:
        return _authenticate_jwt(cookie_jwt, db, settings)
    raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)


def get_current_jwt_user(
    ctx: JwtAuthContext = Depends(get_current_jwt_context),
) -> User:
    """Convenience dependency returning the user authenticated by a session JWT."""
    return ctx.user


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Authenticate a session JWT (Bearer or HttpOnly cookie + CSRF) or active MCP bearer token."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials.strip()
        if raw_token.startswith(MCP_TOKEN_PREFIX):
            user, _token_record = resolve_mcp_token(db, raw_token)
            return user
        return _authenticate_jwt(raw_token, db, settings).user
    cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
    if cookie_jwt:
        return _authenticate_jwt(cookie_jwt, db, settings).user
    raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)


def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    """Return authenticated user if Bearer header or cookie is supplied, else None."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials.strip()
        if raw_token.startswith(MCP_TOKEN_PREFIX):
            user, _token_record = resolve_mcp_token(db, raw_token)
            return user
        return _authenticate_jwt(raw_token, db, settings).user
    cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
    if cookie_jwt:
        return _authenticate_jwt(cookie_jwt, db, settings).user
    return None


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
    """Authenticate a session JWT (Bearer or HttpOnly cookie + CSRF) or scoped MCP token."""

    def _dependency(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_settings),
    ) -> User:
        if credentials is not None and credentials.scheme.lower() == "bearer":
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
        cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
        if cookie_jwt:
            return _authenticate_jwt(cookie_jwt, db, settings).user
        raise AppError("Authentication required.", code="AUTH_REQUIRED", status_code=401)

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
