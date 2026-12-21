"""MCP Tool 4: view_cart."""

from __future__ import annotations

from app.auth.token_resolver import get_current_principal
from app.schemas.cart import CartOutput
from app.services.error_handler import raise_tool_error
from app.tools import map_cart_output


def register_view_cart(mcp, client_provider) -> None:
    @mcp.tool(
        name="view_cart",
        description=(
            "View the authenticated user's active shopping cart with restaurant details, item IDs, "
            "live server-computed subtotal, delivery fee, service fee, final payable amount, ETA, "
            "and budget or high-value approval flags."
        ),
    )
    async def view_cart() -> CartOutput:
        try:
            principal = get_current_principal()
            data = await client_provider().request(
                "GET",
                "/api/cart",
                bearer_token=principal.raw_token,
            )
            return map_cart_output(data)
        except Exception as exc:
            raise_tool_error(exc)
            raise
