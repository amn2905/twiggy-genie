"""Authenticated non-tool MCP-layer endpoints for approvals and cart item updates.

Preserves the exact 8 MCP tools in `tools/list` on `/mcp` while routing explicit
user-approved budget-override / high-value approvals and cart-item quantity edits/
removals through `mcp-server` (Bearer-token authenticated, zero direct DB access,
never exposed as LLM-callable tools).
"""

from __future__ import annotations

from urllib.parse import quote

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.auth.token_resolver import get_current_principal
from app.services.commerce_client import CommerceApiClient
from app.services.error_handler import McpDomainError


def _error_response(exc: McpDomainError) -> JSONResponse:
    return JSONResponse(exc.to_payload(), status_code=exc.status_code)


def _require_order_scope(principal) -> JSONResponse | None:
    scopes = set(getattr(principal, "scopes", ()) or ())
    if "mcp:order" not in scopes:
        return _error_response(
            McpDomainError(
                "INSUFFICIENT_SCOPE",
                "MCP token is missing required scope 'mcp:order'.",
                status_code=403,
            )
        )
    return None


def build_action_routes(client_provider) -> list[Route]:
    async def _read_json(request: Request) -> dict:
        try:
            body = await request.json()
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}

    async def approve_budget(request: Request) -> JSONResponse:
        principal = get_current_principal()
        if (err := _require_order_scope(principal)) is not None:
            return err
        body = await _read_json(request)
        conf_id = str(body.get("confirmation_id", "")).strip()
        if not conf_id:
            return _error_response(
                McpDomainError("CONFIRMATION_REQUIRED", "confirmation_id is required.", status_code=400)
            )
        try:
            client: CommerceApiClient = client_provider()
            data = await client.request(
                "POST",
                f"/api/checkout/confirmations/{quote(conf_id, safe='')}/approve-budget-override",
                bearer_token=principal.raw_token,
            )
            return JSONResponse(data, status_code=200)
        except McpDomainError as exc:
            return _error_response(exc)

    async def approve_high_value(request: Request) -> JSONResponse:
        principal = get_current_principal()
        if (err := _require_order_scope(principal)) is not None:
            return err
        body = await _read_json(request)
        conf_id = str(body.get("confirmation_id", "")).strip()
        if not conf_id:
            return _error_response(
                McpDomainError("CONFIRMATION_REQUIRED", "confirmation_id is required.", status_code=400)
            )
        try:
            client: CommerceApiClient = client_provider()
            data = await client.request(
                "POST",
                f"/api/checkout/confirmations/{quote(conf_id, safe='')}/approve-high-value",
                bearer_token=principal.raw_token,
            )
            return JSONResponse(data, status_code=200)
        except McpDomainError as exc:
            return _error_response(exc)

    async def update_cart_item(request: Request) -> JSONResponse:
        principal = get_current_principal()
        if (err := _require_order_scope(principal)) is not None:
            return err
        item_id = request.path_params["item_id"]
        body = await _read_json(request)
        quantity = body.get("quantity")
        if not isinstance(quantity, int) or quantity < 1 or quantity > 50:
            return _error_response(
                McpDomainError("VALIDATION_ERROR", "quantity must be an integer between 1 and 50.", status_code=422)
            )
        try:
            client: CommerceApiClient = client_provider()
            data = await client.request(
                "PATCH",
                f"/api/cart/items/{quote(item_id, safe='')}",
                bearer_token=principal.raw_token,
                json_body={"quantity": quantity},
            )
            return JSONResponse(data, status_code=200)
        except McpDomainError as exc:
            return _error_response(exc)

    async def remove_cart_item(request: Request) -> JSONResponse:
        principal = get_current_principal()
        if (err := _require_order_scope(principal)) is not None:
            return err
        item_id = request.path_params["item_id"]
        try:
            client: CommerceApiClient = client_provider()
            data = await client.request(
                "DELETE",
                f"/api/cart/items/{quote(item_id, safe='')}",
                bearer_token=principal.raw_token,
            )
            return JSONResponse(data, status_code=200)
        except McpDomainError as exc:
            return _error_response(exc)

    async def clear_cart(_request: Request) -> JSONResponse:
        principal = get_current_principal()
        if (err := _require_order_scope(principal)) is not None:
            return err
        try:
            client: CommerceApiClient = client_provider()
            data = await client.request(
                "DELETE",
                "/api/cart",
                bearer_token=principal.raw_token,
            )
            return JSONResponse(data, status_code=200)
        except McpDomainError as exc:
            return _error_response(exc)

    return [
        Route("/mcp/approvals/budget-override", endpoint=approve_budget, methods=["POST"]),
        Route("/mcp/approvals/high-value", endpoint=approve_high_value, methods=["POST"]),
        Route("/mcp/cart-actions/items/{item_id}", endpoint=update_cart_item, methods=["PATCH"]),
        Route("/mcp/cart-actions/items/{item_id}", endpoint=remove_cart_item, methods=["DELETE"]),
        Route("/mcp/cart-actions", endpoint=clear_cart, methods=["DELETE"]),
    ]
