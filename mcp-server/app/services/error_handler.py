"""Maps Commerce API and auth failures to canonical MCP error codes."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from app.auth.token_resolver import TokenAuthError

# Normalize Commerce API error codes to the canonical MCP error taxonomy.
_CODE_MAP: dict[str, str] = {
    "AUTH_REQUIRED": "AUTHENTICATION_REQUIRED",
    "DIETARY_VIOLATION": "DIETARY_RESTRICTION",
    "BUDGET_OVERRIDE_REQUIRED": "BUDGET_APPROVAL_REQUIRED",
    "HIGH_VALUE_CONFIRMATION_REQUIRED": "HIGH_VALUE_APPROVAL_REQUIRED",
    "CART_MODIFIED_AFTER_PREVIEW": "CART_MODIFIED",
    "ORDER_NOT_CANCELLABLE": "ORDER_CANNOT_BE_CANCELLED",
}


class McpDomainError(Exception):
    """Structured error returned safely to MCP clients without leaking internals."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = _CODE_MAP.get(code, code)
        self.message = message
        self.status_code = status_code
        self.details = details

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "error": {
                "code": self.code,
                "message": self.message,
                "http_status": self.status_code,
            }
        }
        if self.details:
            payload["error"]["details"] = self.details
        return payload


def raise_tool_error(exc: Exception) -> None:
    """Convert known domain/auth errors into an MCP ToolError with JSON payload."""
    if isinstance(exc, McpDomainError):
        raise ToolError(json.dumps(exc.to_payload(), ensure_ascii=True)) from exc
    if isinstance(exc, TokenAuthError):
        err = McpDomainError(exc.code, exc.message, status_code=exc.status_code)
        raise ToolError(json.dumps(err.to_payload(), ensure_ascii=True)) from exc
    fallback = McpDomainError(
        "INTERNAL_ERROR",
        "An unexpected error occurred while executing the tool.",
        status_code=500,
    )
    raise ToolError(json.dumps(fallback.to_payload(), ensure_ascii=True)) from exc
