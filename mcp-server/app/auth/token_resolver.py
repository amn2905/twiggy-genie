"""Per-request authenticated user resolution via Commerce API internal endpoint."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Resolved user identity and dietary profile bound to a single MCP request."""

    raw_token: str
    user_id: str
    name: str
    email: str
    scopes: tuple[str, ...]
    diet: str
    allergens: tuple[str, ...]
    city: str | None
    default_budget: int | None
    default_address: str | None
    lat: float | None
    lng: float | None


class TokenAuthError(Exception):
    """Structured authentication error safe to return to MCP clients."""

    def __init__(self, code: str, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


_current_principal: ContextVar[AuthenticatedPrincipal | None] = ContextVar(
    "mcp_current_principal", default=None
)


def set_current_principal(principal: AuthenticatedPrincipal):
    return _current_principal.set(principal)


def reset_current_principal(token) -> None:
    _current_principal.reset(token)


def get_current_principal() -> AuthenticatedPrincipal:
    """Retrieve the authenticated principal for the active MCP tool invocation."""
    principal = _current_principal.get()
    if principal is None:
        raise TokenAuthError(
            "AUTHENTICATION_REQUIRED",
            "A valid Bearer token is required to execute MCP tools.",
            status_code=401,
        )
    return principal


async def resolve_bearer_token(
    raw_token: str,
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> AuthenticatedPrincipal:
    """Validate an opaque MCP bearer token against Commerce API internal resolver."""
    if not raw_token:
        raise TokenAuthError(
            "AUTHENTICATION_REQUIRED",
            "Authorization header with Bearer token is required.",
            status_code=401,
        )

    if not settings.internal_service_secret or len(settings.internal_service_secret) < 16:
        raise TokenAuthError(
            "AUTH_SERVICE_MISCONFIGURED",
            "Internal authentication secret is not configured.",
            status_code=503,
        )

    try:
        response = await http_client.post(
            f"{settings.commerce_api_base_url}/internal/auth/resolve-mcp-token",
            headers={"X-Internal-Service-Secret": settings.internal_service_secret},
            json={"token": raw_token},
            timeout=settings.request_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise TokenAuthError(
            "AUTH_SERVICE_UNAVAILABLE",
            "Unable to verify bearer token with Commerce API.",
            status_code=503,
        ) from exc

    if response.status_code != 200:
        code = "INVALID_TOKEN"
        message = "Invalid bearer token."
        try:
            body: dict[str, Any] = response.json()
            err = body.get("error", {})
            api_code = str(err.get("code", ""))
            if api_code in {"TOKEN_EXPIRED", "TOKEN_REVOKED", "INVALID_TOKEN", "ACCOUNT_INACTIVE"}:
                code = api_code
            if err.get("message"):
                message = str(err["message"])
        except Exception:
            pass
        status_code = 403 if response.status_code == 403 else (503 if response.status_code >= 500 else 401)
        raise TokenAuthError(code=code, message=message, status_code=status_code)

    data = response.json()
    return AuthenticatedPrincipal(
        raw_token=raw_token,
        user_id=str(data["user_id"]),
        name=str(data["name"]),
        email=str(data["email"]),
        scopes=tuple(str(s) for s in data.get("scopes", [])),
        diet=str(data["diet"]),
        allergens=tuple(str(a) for a in data.get("allergens", [])),
        city=data.get("city"),
        default_budget=data.get("default_budget"),
        default_address=data.get("default_address"),
        lat=data.get("lat"),
        lng=data.get("lng"),
    )
