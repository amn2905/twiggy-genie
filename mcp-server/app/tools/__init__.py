"""Exact eight Twiggy MCP tools registered on FastMCP."""

from __future__ import annotations

from app.schemas.cart import CartLineItem, CartOutput
from app.schemas.restaurant import RestaurantItem
from app.services.commerce_client import CommerceApiClient


def map_restaurant(raw: dict) -> RestaurantItem:
    return RestaurantItem(
        id=str(raw["id"]),
        name=str(raw["name"]),
        cuisine=str(raw["cuisine"]),
        rating=float(raw["rating"]),
        city=str(raw["city"]),
        open_hours=str(raw["open_hours"]),
        is_open=bool(raw["is_open"]),
        price_band=int(raw["price_band"]),
        estimated_eta_minutes=raw.get("estimated_eta_minutes"),
        distance_km=raw.get("distance_km"),
        eta_basis=raw.get("eta_basis"),
        untrusted_description=raw.get("description"),
    )


def map_cart_output(raw: dict) -> CartOutput:
    pricing = raw["pricing"]
    rest = raw.get("restaurant")
    items = [
        CartLineItem(
            cart_item_id=str(item["id"]),
            dish_id=str(item["dish_id"]),
            dish_name=str(item["dish_name"]),
            veg_type=item.get("veg_type"),
            jain_friendly=item.get("jain_friendly"),
            allergens=item.get("allergens"),
            is_allergen_data_known=bool(item["is_allergen_data_known"]),
            is_diet_data_known=bool(item["is_diet_data_known"]),
            is_available=bool(item["is_available"]),
            quantity=int(item["quantity"]),
            unit_price_inr=int(item["unit_price"]),
            item_total_inr=int(item["line_total"]),
        )
        for item in raw.get("items", [])
    ]
    return CartOutput(
        cart_id=str(raw["id"]) if raw.get("id") is not None else None,
        status=str(raw["status"]),
        restaurant=map_restaurant(rest) if isinstance(rest, dict) else None,
        items=items,
        subtotal_inr=int(pricing["subtotal"]),
        delivery_fee_inr=int(pricing["delivery_fee"]),
        service_fee_inr=int(pricing["service_fee"]),
        final_total_inr=int(pricing["total_amount"]),
        currency=str(pricing.get("currency", "INR")),
        estimated_eta_minutes=raw.get("estimated_eta_minutes"),
        eta_basis=raw.get("eta_basis"),
        saved_default_budget_inr=raw.get("saved_default_budget"),
        requires_budget_override=bool(raw.get("requires_budget_override", False)),
        budget_excess_inr=int(raw.get("budget_excess_inr", 0)),
        requires_high_value_confirm=bool(raw.get("requires_high_value_confirm", False)),
        updated_at=raw.get("updated_at"),
    )


def register_all_tools(mcp, client_provider) -> None:
    """Register strictly the eight required Twiggy MCP tools."""
    from app.tools.add_to_cart import register_add_to_cart
    from app.tools.cancel_order import register_cancel_order
    from app.tools.get_menu import register_get_menu
    from app.tools.place_order import register_place_order
    from app.tools.preview_order import register_preview_order
    from app.tools.search_restaurants import register_search_restaurants
    from app.tools.track_order import register_track_order
    from app.tools.view_cart import register_view_cart

    register_search_restaurants(mcp, client_provider)
    register_get_menu(mcp, client_provider)
    register_add_to_cart(mcp, client_provider)
    register_view_cart(mcp, client_provider)
    register_preview_order(mcp, client_provider)
    register_place_order(mcp, client_provider)
    register_track_order(mcp, client_provider)
    register_cancel_order(mcp, client_provider)


__all__ = ["CommerceApiClient", "map_restaurant", "map_cart_output", "register_all_tools"]
