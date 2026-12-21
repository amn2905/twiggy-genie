"""MCP Tool 3: add_to_cart."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.auth.token_resolver import get_current_principal
from app.schemas.cart import CartOutput
from app.services.error_handler import raise_tool_error
from app.tools import map_cart_output


def register_add_to_cart(mcp, client_provider) -> None:
    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish (e.g. dish_id='D0001') to the authenticated user's cart via Commerce API. "
            "All restaurant-open, dish-availability, dietary, allergen, unknown-metadata, quantity "
            "(1-50), and single-restaurant cart checks are enforced authoritatively in backend code."
        ),
    )
    async def add_to_cart(
        dish_id: Annotated[str, Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")],
        quantity: Annotated[int, Field(ge=1, le=50)] = 1,
    ) -> CartOutput:
        try:
            principal = get_current_principal()
            data = await client_provider().request(
                "POST",
                "/api/cart/items",
                bearer_token=principal.raw_token,
                json_body={"dish_id": dish_id.strip().upper(), "quantity": quantity},
            )
            return map_cart_output(data)
        except Exception as exc:
            raise_tool_error(exc)
            raise
