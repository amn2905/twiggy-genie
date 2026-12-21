"""MCP Tool 8: cancel_order."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.auth.token_resolver import get_current_principal
from app.schemas.order import CancelOrderOutput, OrderStatusEvent
from app.services.error_handler import raise_tool_error


def register_cancel_order(mcp, client_provider) -> None:
    @mcp.tool(
        name="cancel_order",
        description=(
            "Cancel an eligible order belonging to the authenticated user by order_id (UUID). "
            "Permitted before OUT_FOR_DELIVERY (PLACED, ACCEPTED, PREPARING); rejected otherwise."
        ),
    )
    async def cancel_order(
        order_id: Annotated[str, Field(min_length=1, max_length=64)],
        reason: Annotated[str | None, Field(max_length=300)] = None,
    ) -> CancelOrderOutput:
        try:
            principal = get_current_principal()
            cleaned_id = order_id.strip()
            body = {"reason": reason.strip()} if reason and reason.strip() else None
            data = await client_provider().request(
                "POST",
                f"/api/orders/{cleaned_id}/cancel",
                bearer_token=principal.raw_token,
                json_body=body,
            )
            return CancelOrderOutput(
                order_id=str(data["id"]),
                order_number=str(data["order_number"]),
                restaurant_id=str(data["restaurant_id"]),
                restaurant_name=str(data["restaurant_name"]),
                status=str(data["status"]),
                cancelled_at=data.get("cancelled_at"),
                cancellation_reason=data.get("cancellation_reason"),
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
            )
        except Exception as exc:
            raise_tool_error(exc)
            raise
