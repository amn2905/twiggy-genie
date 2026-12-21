"""Official MCP Python SDK Streamable HTTP client wrapper + MCP-layer actions."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import Settings


@dataclass(frozen=True)
class McpToolResult:
    is_error: bool
    payload: dict[str, Any]
    raw_text: str


class McpClientError(Exception):
    def __init__(self, code: str, message: str, *, uncertain: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.uncertain = uncertain


def parse_mcp_call_result(result: Any) -> McpToolResult:
    text = ""
    content = getattr(result, "content", None) or []
    if content:
        text = getattr(content[0], "text", "") or ""
    is_error = bool(getattr(result, "isError", False))

    if not text:
        return McpToolResult(is_error=is_error, payload={}, raw_text="")

    candidate = text
    if is_error and "{" in text and not text.lstrip().startswith("{"):
        candidate = text[text.find("{") :]

    try:
        parsed = json.loads(candidate)
        if not isinstance(parsed, dict):
            parsed = {"result": parsed}
    except json.JSONDecodeError:
        parsed = {"error": {"code": "TOOL_ERROR", "message": text}} if is_error else {"text": text}
    return McpToolResult(is_error=is_error, payload=parsed, raw_text=text)


class TwiggyMcpClient:
    """Thin client talking strictly to Twiggy MCP Server over Streamable HTTP."""

    def __init__(
        self,
        *,
        session: ClientSession,
        mcp_base_url: str,
        raw_bearer_token: str,
        http_client: httpx.AsyncClient,
        timeout_seconds: float,
    ) -> None:
        self._session = session
        self._mcp_base_url = mcp_base_url.rstrip("/")
        self._token = raw_bearer_token
        self._http = http_client
        self._timeout = timeout_seconds

    async def list_tools(self) -> list[Any]:
        res = await self._session.list_tools()
        return list(res.tools)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> McpToolResult:
        try:
            raw = await self._session.call_tool(name, arguments)
            return parse_mcp_call_result(raw)
        except httpx.TimeoutException as exc:
            raise McpClientError("TOOL_TIMEOUT", f"Tool '{name}' timed out.", uncertain=(name == "place_order")) from exc
        except httpx.RequestError as exc:
            raise McpClientError("MCP_UNAVAILABLE", f"Lost connection to MCP server during '{name}'.", uncertain=(name == "place_order")) from exc
        except Exception as exc:
            # Any network/stream break during place_order must be treated as uncertain!
            raise McpClientError(
                "MCP_CALL_ERROR",
                f"Failed to execute MCP tool '{name}'.",
                uncertain=(name == "place_order"),
            ) from exc

    async def _mcp_action(
        self, method: str, path: str, *, json_body: dict[str, Any] | None = None
    ) -> McpToolResult:
        url = f"{self._mcp_base_url}{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            resp = await self._http.request(
                method, url, headers=headers, json=json_body, timeout=self._timeout
            )
        except httpx.TimeoutException as exc:
            raise McpClientError("MCP_ACTION_TIMEOUT", "MCP action timed out.") from exc
        except httpx.RequestError as exc:
            raise McpClientError("MCP_UNAVAILABLE", "Unable to reach MCP server.") from exc

        try:
            data = resp.json()
        except Exception:
            data = {"error": {"code": f"HTTP_{resp.status_code}", "message": "Unexpected MCP response."}}
        return McpToolResult(
            is_error=resp.status_code >= 400,
            payload=data if isinstance(data, dict) else {"result": data},
            raw_text="",
        )

    async def approve_budget_override(self, confirmation_id: str) -> McpToolResult:
        return await self._mcp_action(
            "POST", "/mcp/approvals/budget-override", json_body={"confirmation_id": confirmation_id}
        )

    async def approve_high_value(self, confirmation_id: str) -> McpToolResult:
        return await self._mcp_action(
            "POST", "/mcp/approvals/high-value", json_body={"confirmation_id": confirmation_id}
        )

    async def update_cart_item(self, item_id: str, quantity: int) -> McpToolResult:
        return await self._mcp_action(
            "PATCH", f"/mcp/cart-actions/items/{item_id}", json_body={"quantity": quantity}
        )

    async def remove_cart_item(self, item_id: str) -> McpToolResult:
        return await self._mcp_action("DELETE", f"/mcp/cart-actions/items/{item_id}")

    async def clear_cart(self) -> McpToolResult:
        return await self._mcp_action("DELETE", "/mcp/cart-actions")


@asynccontextmanager
async def open_mcp_client(settings: Settings, raw_bearer_token: str):
    """Open an authenticated Streamable HTTP session using the official MCP SDK."""
    headers = {"Authorization": f"Bearer {raw_bearer_token}"}
    async with httpx.AsyncClient(headers=headers, timeout=settings.http_timeout_seconds) as action_http:
        async with streamable_http_client(settings.mcp_server_url, http_client=action_http) as (
            read,
            write,
            _get_sid,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield TwiggyMcpClient(
                    session=session,
                    mcp_base_url=settings.mcp_base_url,
                    raw_bearer_token=raw_bearer_token,
                    http_client=action_http,
                    timeout_seconds=settings.tool_timeout_seconds,
                )
