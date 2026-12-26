"""FastAPI authentication and shared runtime dependencies for Genie Agent."""

from __future__ import annotations

from dataclasses import dataclass
import hmac

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.conversations.crypto import ConfirmationCipher, CryptoConfigError
from app.conversations.database import get_db
from app.mcp.token_bridge import (
    AuthBridgeError,
    AuthenticatedUserContext,
    validate_user_jwt,
)

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedSession:
    raw_jwt: str
    user: AuthenticatedUserContext


def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


def get_cipher(request: Request) -> ConfirmationCipher:
    cipher = getattr(request.app.state, "cipher", None)
    if cipher is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": {
                    "code": "ENCRYPTION_NOT_CONFIGURED",
                    "message": "GENIE_ENCRYPTION_KEY is not properly configured.",
                }
            },
        )
    return cipher


_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


async def get_authenticated_session(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> AuthenticatedSession:
    """Validate Commerce API session JWT via Bearer header or HttpOnly cookie + CSRF."""
    raw_jwt = ""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_jwt = credentials.credentials.strip()
    else:
        cookie_jwt = request.cookies.get(settings.cookie_access_name, "").strip()
        if cookie_jwt:
            if request.method.upper() in _UNSAFE_METHODS:
                csrf_cookie = request.cookies.get(settings.cookie_csrf_name, "").strip()
                csrf_header = request.headers.get("X-CSRF-Token", "").strip()
                if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail={
                            "error": {
                                "code": "CSRF_VALIDATION_FAILED",
                                "message": "Missing or invalid CSRF token for cookie-authenticated request.",
                            }
                        },
                    )
            raw_jwt = cookie_jwt

    if not raw_jwt:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "AUTHENTICATION_REQUIRED", "message": "Bearer JWT or session cookie required."}},
        )
    if raw_jwt.startswith("tg_mcp_"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "JWT_REQUIRED", "message": "Genie chat requires a user session JWT."}},
        )
    try:
        user = await validate_user_jwt(raw_jwt, settings, http_client)
    except AuthBridgeError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"error": {"code": exc.code, "message": exc.message}},
        ) from exc
    return AuthenticatedSession(raw_jwt=raw_jwt, user=user)


def build_cipher_from_settings(settings: Settings) -> ConfirmationCipher | None:
    try:
        return ConfirmationCipher(settings.encryption_key)
    except CryptoConfigError:
        return None


__all__ = [
    "get_db",
    "get_http_client",
    "get_cipher",
    "get_authenticated_session",
    "AuthenticatedSession",
    "build_cipher_from_settings",
]
