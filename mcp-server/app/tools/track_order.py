"""MCP Tool 7: track_order."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.auth.token_resolver import get_current_principal
from app.schemas.order import OrderLineItem, OrderStatusEvent, TrackOrderOutput
from app.services.error_handler import raise_tool_error


def register_track_order(mcp, client_provider) -> None:
    @mcp.tool(
        name="track_order",
        description=(
            "Track an order belonging to the authenticated user by order_id (UUID). "
            "Returns order number, restaurant, immutable item snapshots, current status, "
            "full status history, and ETA timestamps."
        ),
    )
    async def track_order(
        order_id: Annotated[str, Field(min_length=1, max_length=64)],
    ) -> TrackOrderOutput:
        try:
            principal = get_current_principal()
            cleaned_id = order_id.strip()
            data = await client_provider().request(
                "GET",
                f"/api/orders/{cleaned_id}",
                bearer_token=principal.raw_token,
            )
            return TrackOrderOutput(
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
                current_status=str(data["status"]),
                status_history=[
                    OrderStatusEvent(
                        previous_status=e.get("previous_status"),
                        new_status=str(e["new_status"]),
                        actor=str(e["actor"]),
                        changed_at=e["changed_at"],
                        description=e.get("description"),
                    )
                    for e in data.get("status_history", [])
                ],
                subtotal_inr=int(data["subtotal"]),
                delivery_fee_inr=int(data["delivery_fee"]),
                service_fee_inr=int(data["service_fee"]),
                total_payable_inr=int(data["total_amount"]),
                eta_minutes=data.get("eta_minutes"),
                estimated_delivery_time=data.get("estimated_delivery_time"),
                delivery_address=str(data["delivery_address"]),
                cancelled_at=data.get("cancelled_at"),
                cancellation_reason=data.get("cancellation_reason"),
                created_at=data["created_at"],
                updated_at=data["updated_at"],
                status_updated_at=data["status_updated_at"],
            )
        except Exception as exc:
            raise_tool_error(exc)
            raise
