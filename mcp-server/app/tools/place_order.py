"""MCP Tool 6: place_order."""

from __future__ import annotations

from app.auth.token_resolver import get_current_principal
from app.schemas.order import OrderLineItem, PlaceOrderOutput
from app.services.error_handler import McpDomainError, raise_tool_error


def register_place_order(mcp, client_provider) -> None:
    @mcp.tool(
        name="place_order",
        description=(
            "Place an order using a valid, unexpired, single-use confirmation_id returned by "
            "preview_order after explicit user confirmation. Commerce API atomically verifies "
            "ownership, expiration, cart fingerprint, prices, availability, dietary/allergen "
            "guardrails, and independent budget-override / high-value approvals. "
            "Approval flags cannot be supplied through this tool."
        ),
    )
    async def place_order(confirmation_id: str) -> PlaceOrderOutput:
        try:
            principal = get_current_principal()
            cleaned = (confirmation_id or "").strip()
            if not cleaned:
                raise McpDomainError(
                    "CONFIRMATION_REQUIRED",
                    "A valid confirmation_id from preview_order is required before placing an order.",
                    status_code=400,
                )
            data = await client_provider().request(
                "POST",
                "/api/checkout/place-order",
                bearer_token=principal.raw_token,
                json_body={"confirmation_id": cleaned},
            )
            return PlaceOrderOutput(
                order_id=str(data["id"]),
                order_number=str(data["order_number"]),
                restaurant_id=str(data["restaurant_id"]),
                restaurant_name=str(data["restaurant_name"]),
                items=[
                    OrderLineItem(
                        dish_id=str(i["dish_id"]),
                        dish_name=str(i["dish_name_snapshot"]),
                        veg_type=i.get("veg_type_snapshot"),
                        jain_friendly=i.get("jain_friendly_snapshot"),
                        allergens=i.get("allergens_snapshot"),
                        quantity=int(i["quantity"]),
                        unit_price_inr=int(i["unit_price"]),
                        total_price_inr=int(i["total_price"]),
                    )
                    for i in data.get("items", [])
                ],
                subtotal_inr=int(data["subtotal"]),
                delivery_fee_inr=int(data["delivery_fee"]),
                service_fee_inr=int(data["service_fee"]),
                total_payable_inr=int(data["total_amount"]),
                status=str(data["status"]),
                eta_minutes=data.get("eta_minutes"),
                estimated_delivery_time=data.get("estimated_delivery_time"),
                delivery_address=str(data["delivery_address"]),
                budget_override_used=bool(data.get("budget_override_used", False)),
                high_value_confirmed=bool(data.get("high_value_confirmed", False)),
            )
        except Exception as exc:
            raise_tool_error(exc)
            raise
