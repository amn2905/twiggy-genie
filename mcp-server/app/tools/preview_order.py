"""MCP Tool 5: preview_order."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.auth.token_resolver import get_current_principal
from app.schemas.common import ValidationInfo
from app.schemas.order import PreviewLineItem, PreviewOrderOutput
from app.services.error_handler import raise_tool_error


def register_preview_order(mcp, client_provider) -> None:
    @mcp.tool(
        name="preview_order",
        description=(
            "Generate a secure, expiring order preview from the authenticated user's active cart. "
            "Revalidates dietary rules, allergens, restaurant status, dish availability, and live prices, "
            "and returns a backend-generated single-use confirmation_id plus any required budget "
            "override or > INR 2,000 high-value confirmation steps. Never place an order without "
            "showing this preview and obtaining explicit user confirmation."
        ),
    )
    async def preview_order(
        delivery_address: Annotated[str | None, Field(min_length=1, max_length=500)] = None,
    ) -> PreviewOrderOutput:
        try:
            principal = get_current_principal()
            body = {"delivery_address": delivery_address.strip()} if delivery_address else None
            data = await client_provider().request(
                "POST",
                "/api/checkout/preview",
                bearer_token=principal.raw_token,
                json_body=body,
            )
            next_steps: list[str] = []
            conf_id = str(data["confirmation_id"])
            if data.get("requires_budget_override") and not data.get("budget_override_approved"):
                next_steps.append(
                    f"Explicit user budget-override approval required via POST "
                    f"/api/checkout/confirmations/{conf_id}/approve-budget-override before calling place_order."
                )
            if data.get("requires_high_value_confirm") and not data.get("high_value_approved"):
                next_steps.append(
                    f"Explicit user high-value confirmation (> INR {data['high_value_threshold_inr']}) required via "
                    f"POST /api/checkout/confirmations/{conf_id}/approve-high-value before calling place_order."
                )
            if not next_steps:
                next_steps.append(
                    "Show this preview to the user and wait for explicit confirmation before calling place_order(confirmation_id)."
                )

            return PreviewOrderOutput(
                confirmation_id=conf_id,
                expires_at=data["expires_at"],
                restaurant_id=str(data["restaurant_id"]),
                restaurant_name=str(data["restaurant_name"]),
                items=[
                    PreviewLineItem(
                        dish_id=str(i["dish_id"]),
                        dish_name=str(i["dish_name"]),
                        veg_type=i.get("veg_type"),
                        jain_friendly=i.get("jain_friendly"),
                        allergens=i.get("allergens"),
                        quantity=int(i["quantity"]),
                        unit_price_inr=int(i["unit_price"]),
                        line_total_inr=int(i["line_total"]),
                    )
                    for i in data.get("items", [])
                ],
                subtotal_inr=int(data["subtotal"]),
                delivery_fee_inr=int(data["delivery_fee"]),
                service_fee_inr=int(data["service_fee"]),
                final_total_inr=int(data["final_total"]),
                currency=str(data.get("currency", "INR")),
                delivery_address=str(data["delivery_address"]),
                eta_minutes=int(data["eta_minutes"]),
                eta_basis=str(data["eta_basis"]),
                dietary_validation=ValidationInfo(**data["dietary_validation"]),
                allergen_validation=ValidationInfo(**data["allergen_validation"]),
                saved_default_budget_inr=data.get("saved_default_budget"),
                budget_excess_inr=int(data.get("budget_excess_inr", 0)),
                requires_budget_override=bool(data.get("requires_budget_override", False)),
                budget_override_approved=bool(data.get("budget_override_approved", False)),
                requires_high_value_confirm=bool(data.get("requires_high_value_confirm", False)),
                high_value_approved=bool(data.get("high_value_approved", False)),
                high_value_threshold_inr=int(data.get("high_value_threshold_inr", 2000)),
                required_next_steps=next_steps,
            )
        except Exception as exc:
            raise_tool_error(exc)
            raise
