"""User-scoped shopping cart service enforcing guardrails and single-restaurant carts."""

from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.errors import AppError
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.order import OrderConfirmation
from app.models.user import User
from app.schemas.cart import CartItemResponse, CartResponse, PriceBreakdown
from app.schemas.catalog import RestaurantSummary
from app.services.guardrails import (
    calculate_pricing,
    evaluate_budget_and_high_value,
    validate_dish_for_user,
)
from app.utils.eta import estimate_delivery_eta

MAX_ITEM_QUANTITY = 50


def invalidate_pending_confirmations(session: Session, cart_id: uuid.UUID) -> None:
    """Invalidate any pending order confirmations whenever the cart changes."""
    session.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.status == "pending",
        )
        .values(status="invalidated")
    )


def _get_active_cart(session: Session, user_id: uuid.UUID, *, for_update: bool = False) -> Cart | None:
    stmt = (
        select(Cart)
        .options(
            joinedload(Cart.restaurant),
            joinedload(Cart.items).joinedload(CartItem.dish),
        )
        .where(Cart.user_id == user_id, Cart.status == "active")
    )
    if for_update:
        # Lock only the carts row; PostgreSQL forbids FOR UPDATE on outer-joined nullable sides.
        stmt = stmt.with_for_update(of=Cart)
    return session.execute(stmt).unique().scalar_one_or_none()


def build_cart_response(
    session: Session, user: User, settings: Settings, cart: Cart | None = None
) -> CartResponse:
    """Build an authoritative CartResponse computed from live dish prices."""
    profile = user.profile
    saved_budget = profile.default_budget if profile else None
    active = cart if cart is not None else _get_active_cart(session, user.id)

    if active is None or not active.items:
        return CartResponse(
            id=active.id if active else None,
            status=active.status if active else "empty",
            restaurant=None,
            items=[],
            pricing=PriceBreakdown(subtotal=0, delivery_fee=0, service_fee=0, total_amount=0),
            estimated_eta_minutes=None,
            eta_basis=None,
            saved_default_budget=saved_budget,
            requires_budget_override=False,
            budget_excess_inr=0,
            requires_high_value_confirm=False,
            updated_at=active.updated_at if active else None,
        )

    item_responses: list[CartItemResponse] = []
    line_totals: list[int] = []
    max_prep = 0
    for item in sorted(active.items, key=lambda ci: ci.created_at):
        dish = item.dish
        live_price = dish.price
        line_total = live_price * item.quantity
        line_totals.append(line_total)
        max_prep = max(max_prep, dish.prep_minutes)
        item_responses.append(
            CartItemResponse(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=dish.allergens if isinstance(dish.allergens, list) else None,
                is_allergen_data_known=isinstance(dish.allergens, list),
                is_diet_data_known=dish.veg_type is not None,
                is_available=dish.is_available,
                quantity=item.quantity,
                unit_price=live_price,
                line_total=line_total,
            )
        )

    pricing = calculate_pricing(
        line_totals=line_totals,
        delivery_fee_inr=settings.base_delivery_fee_inr,
        service_fee_inr=settings.service_fee_inr,
    )
    budget_eval = evaluate_budget_and_high_value(
        default_budget=saved_budget,
        total_amount=pricing.total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )

    restaurant = active.restaurant
    rest_summary: RestaurantSummary | None = None
    eta_minutes: int | None = None
    eta_basis: str | None = None
    if restaurant is not None:
        est = estimate_delivery_eta(
            prep_minutes=max_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=profile.lat if profile else None,
            user_lng=profile.lng if profile else None,
            user_city=profile.city if profile else None,
            avg_speed_kmh=settings.eta_avg_speed_kmh,
            fallback_travel_minutes=settings.eta_fallback_travel_minutes,
        )
        eta_minutes = est.eta_minutes
        eta_basis = est.basis
        rest_summary = RestaurantSummary.model_validate(restaurant)
        rest_summary.estimated_eta_minutes = est.eta_minutes
        rest_summary.distance_km = est.distance_km
        rest_summary.eta_basis = est.basis

    return CartResponse(
        id=active.id,
        status=active.status,
        restaurant=rest_summary,
        items=item_responses,
        pricing=PriceBreakdown(
            subtotal=pricing.subtotal,
            delivery_fee=pricing.delivery_fee,
            service_fee=pricing.service_fee,
            total_amount=pricing.total_amount,
        ),
        estimated_eta_minutes=eta_minutes,
        eta_basis=eta_basis,
        saved_default_budget=saved_budget,
        requires_budget_override=budget_eval.requires_budget_override,
        budget_excess_inr=budget_eval.budget_excess_inr,
        requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        updated_at=active.updated_at,
    )


def add_item_to_cart(
    session: Session,
    user: User,
    dish_id: str,
    quantity: int,
    settings: Settings,
) -> CartResponse:
    """Validate guardrails and add (or increment) a dish inside the user's active cart."""
    if user.profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    cleaned_dish_id = dish_id.strip().upper()
    dish = session.get(Dish, cleaned_dish_id)
    if dish is None:
        raise AppError(
            f"Dish '{dish_id}' was not found.",
            code="DISH_NOT_FOUND",
            status_code=404,
        )
    restaurant = session.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise AppError(
            f"Restaurant '{dish.restaurant_id}' was not found.",
            code="RESTAURANT_NOT_FOUND",
            status_code=404,
        )

    # Central policy engine: open status, dish availability, diet, and allergens.
    validate_dish_for_user(user.profile, restaurant, dish)

    cart = _get_active_cart(session, user.id, for_update=True)
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=restaurant.id, status="active")
        session.add(cart)
        session.flush()
    elif cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and cart.items:
        raise AppError(
            f"Your active cart contains items from restaurant '{cart.restaurant_id}'. "
            "Clear your cart before adding dishes from another restaurant.",
            code="CART_RESTAURANT_CONFLICT",
            status_code=409,
            details={
                "current_restaurant_id": cart.restaurant_id,
                "requested_restaurant_id": restaurant.id,
            },
        )
    else:
        cart.restaurant_id = restaurant.id

    existing_item = session.execute(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
    ).scalar_one_or_none()
    if existing_item is not None:
        new_qty = existing_item.quantity + quantity
        if new_qty > MAX_ITEM_QUANTITY:
            raise AppError(
                f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}.",
                code="QUANTITY_LIMIT_EXCEEDED",
                status_code=400,
            )
        existing_item.quantity = new_qty
        existing_item.unit_price = dish.price
    else:
        session.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )

    invalidate_pending_confirmations(session, cart.id)
    session.commit()
    session.expire_all()
    return build_cart_response(session, session.get(User, user.id) or user, settings)


def update_cart_item(
    session: Session,
    user: User,
    item_id: uuid.UUID,
    quantity: int,
    settings: Settings,
) -> CartResponse:
    """Update quantity of a user-owned cart item after revalidating guardrails."""
    if user.profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    stmt = (
        select(CartItem)
        .join(Cart, CartItem.cart_id == Cart.id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
            Cart.status == "active",
        )
        .with_for_update(of=CartItem)
    )
    item = session.execute(stmt).scalar_one_or_none()
    if item is None:
        raise AppError("Cart item not found.", code="CART_ITEM_NOT_FOUND", status_code=404)

    dish = session.get(Dish, item.dish_id)
    restaurant = session.get(Restaurant, dish.restaurant_id) if dish else None
    if dish is None or restaurant is None:
        raise AppError("Dish is no longer available.", code="DISH_NOT_FOUND", status_code=404)

    validate_dish_for_user(user.profile, restaurant, dish)

    item.quantity = quantity
    item.unit_price = dish.price
    invalidate_pending_confirmations(session, item.cart_id)
    session.commit()
    session.expire_all()
    return build_cart_response(session, session.get(User, user.id) or user, settings)


def remove_cart_item(
    session: Session, user: User, item_id: uuid.UUID, settings: Settings
) -> CartResponse:
    """Remove a single user-owned cart item and invalidate pending confirmations."""
    stmt = (
        select(CartItem)
        .join(Cart, CartItem.cart_id == Cart.id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
            Cart.status == "active",
        )
        .with_for_update(of=CartItem)
    )
    item = session.execute(stmt).scalar_one_or_none()
    if item is None:
        raise AppError("Cart item not found.", code="CART_ITEM_NOT_FOUND", status_code=404)

    cart_id = item.cart_id
    session.delete(item)
    session.flush()

    remaining = session.execute(
        select(CartItem.id).where(CartItem.cart_id == cart_id).limit(1)
    ).scalar_one_or_none()
    if remaining is None:
        cart = session.get(Cart, cart_id)
        if cart is not None:
            cart.restaurant_id = None

    invalidate_pending_confirmations(session, cart_id)
    session.commit()
    session.expire_all()
    return build_cart_response(session, session.get(User, user.id) or user, settings)


def clear_cart(session: Session, user: User, settings: Settings) -> CartResponse:
    """Remove all items from the authenticated user's active cart."""
    cart = _get_active_cart(session, user.id, for_update=True)
    if cart is not None:
        for item in list(cart.items):
            session.delete(item)
        cart.restaurant_id = None
        invalidate_pending_confirmations(session, cart.id)
        session.commit()
        session.expire_all()
    return build_cart_response(session, session.get(User, user.id) or user, settings)
