"""Short-lived per-request MCP bearer token bridge backed by Commerce API."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedUserContext:
    """Verified user identity and live dietary/safety profile loaded from Commerce API."""

    user_id: uuid.UUID
    name: str
    email: str
    diet: str
    allergens: tuple[str, ...]
    city: str | None
    default_address: str | None
    default_budget: int | None
    lat: float | None
    lng: float | None
    preferred_language: str = "auto"


class AuthBridgeError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class EphemeralMcpToken:
    """In-memory-only short-lived MCP token (never logged or persisted by Genie)."""

    token_id: str
    raw_token: str


async def validate_user_jwt(
    raw_jwt: str, settings: Settings, http_client: httpx.AsyncClient
) -> AuthenticatedUserContext:
    """Verify the user's JWT against Commerce API GET /api/auth/me."""
    if not raw_jwt:
        raise AuthBridgeError("AUTHENTICATION_REQUIRED", "Authentication required.", 401)
    try:
        resp = await http_client.get(
            f"{settings.commerce_api_base_url}/api/auth/me",
            headers={"Authorization": f"Bearer {raw_jwt}"},
            timeout=settings.http_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise AuthBridgeError(
            "COMMERCE_API_UNAVAILABLE",
            "Unable to validate authentication with Commerce API.",
            503,
        ) from exc

    if resp.status_code != 200:
        code = "INVALID_TOKEN"
        msg = "Authentication failed."
        try:
            err = resp.json().get("error", {})
            if err.get("code"):
                code = str(err["code"])
            if err.get("message"):
                msg = str(err["message"])
        except Exception:
            pass
        status_code = 403 if resp.status_code == 403 else 401
        raise AuthBridgeError(code, msg, status_code)

    data = resp.json()
    profile = data["profile"]
    return AuthenticatedUserContext(
        user_id=uuid.UUID(str(data["id"])),
        name=str(data["name"]),
        email=str(data["email"]),
        diet=str(profile["diet"]),
        allergens=tuple(str(a) for a in profile.get("allergens", [])),
        city=profile.get("city"),
        default_address=profile.get("default_address"),
        default_budget=profile.get("default_budget"),
        lat=profile.get("lat"),
        lng=profile.get("lng"),
        preferred_language=str(profile.get("preferred_language") or "auto"),
    )


@asynccontextmanager
async def ephemeral_mcp_token_session(
    raw_jwt: str,
    settings: Settings,
    http_client: httpx.AsyncClient,
    *,
    label: str = "genie-ephemeral",
):
    """Mint a short-lived MCP bearer token in memory and revoke it immediately on exit."""
    try:
        resp = await http_client.post(
            f"{settings.commerce_api_base_url}/api/auth/mcp-tokens",
            headers={"Authorization": f"Bearer {raw_jwt}"},
            json={
                "label": label,
                "expires_in_minutes": settings.mcp_token_ttl_minutes,
                "scopes": ["mcp:read", "mcp:order"],
            },
            timeout=settings.http_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise AuthBridgeError(
            "COMMERCE_API_UNAVAILABLE",
            "Unable to establish secure MCP session.",
            503,
        ) from exc

    if resp.status_code != 201:
        raise AuthBridgeError(
            "MCP_TOKEN_BRIDGE_FAILED",
            "Failed to issue short-lived MCP session credential.",
            502 if resp.status_code >= 500 else resp.status_code,
        )

    body = resp.json()
    tok = EphemeralMcpToken(token_id=str(body["metadata"]["id"]), raw_token=str(body["token"]))
    try:
        yield tok
    finally:
        try:
            await http_client.delete(
                f"{settings.commerce_api_base_url}/api/auth/mcp-tokens/{tok.token_id}",
                headers={"Authorization": f"Bearer {raw_jwt}"},
                timeout=min(settings.http_timeout_seconds, 10.0),
            )
        except Exception as exc:
            logger.warning(
                "ephemeral_mcp_token_revoke_failed",
                extra={"extra_fields": {"token_id": tok.token_id, "error_type": type(exc).__name__}},
            )
