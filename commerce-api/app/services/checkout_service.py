"""Secure checkout preview, independent approvals, and atomic order placement."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import generate_confirmation_id, sha256_hex
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.order import Order, OrderConfirmation, OrderItem, OrderStatusHistory
from app.services.order_events import (
    order_event_broker,
    record_order_event_in_tx,
    serialize_order_event,
)
from app.models.user import User, UserProfile
from app.schemas.checkout import (
    ApprovalResponse,
    OrderPreviewResponse,
    PreviewItemSummary,
    ValidationSummary,
)
from app.services.cart_service import invalidate_pending_confirmations
from app.services.guardrails import (
    calculate_pricing,
    compute_cart_fingerprint,
    evaluate_budget_and_high_value,
    validate_dish_for_user,
    validate_restaurant_open,
)
from app.utils.eta import estimate_delivery_eta
from app.utils.text import sanitize_untrusted_text


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_delivery_address(profile: UserProfile, override_address: str | None) -> str:
    if override_address and override_address.strip():
        return sanitize_untrusted_text(override_address)
    if profile.default_address and profile.default_address.strip():
        return sanitize_untrusted_text(profile.default_address)
    if profile.city and profile.city.strip():
        return sanitize_untrusted_text(profile.city)
    raise AppError(
        "A delivery address is required before checkout. Update your profile or provide one in preview.",
        code="DELIVERY_ADDRESS_REQUIRED",
        status_code=400,
    )


def _lock_active_cart_and_items(
    session: Session, user_id: uuid.UUID
) -> tuple[Cart, list[CartItem], Restaurant, dict[str, Dish]]:
    cart = session.execute(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == "active")
        .with_for_update()
    ).scalar_one_or_none()
    if cart is None or cart.restaurant_id is None:
        raise AppError("Your active cart is empty.", code="CART_EMPTY", status_code=400)

    items = list(
        session.execute(
            select(CartItem)
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.dish_id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if not items:
        raise AppError("Your active cart is empty.", code="CART_EMPTY", status_code=400)

    restaurant = session.execute(
        select(Restaurant).where(Restaurant.id == cart.restaurant_id).with_for_update()
    ).scalar_one_or_none()
    if restaurant is None:
        raise AppError("Restaurant not found.", code="RESTAURANT_NOT_FOUND", status_code=404)

    dish_ids = sorted({item.dish_id for item in items})
    dishes_list = list(
        session.execute(
            select(Dish).where(Dish.id.in_(dish_ids)).order_by(Dish.id.asc()).with_for_update()
        )
        .scalars()
        .all()
    )
    dishes_by_id = {d.id: d for d in dishes_list}
    return cart, items, restaurant, dishes_by_id


def create_order_preview(
    session: Session,
    user: User,
    settings: Settings,
    *,
    delivery_address: str | None = None,
) -> OrderPreviewResponse:
    """Revalidate cart, compute authoritative totals, and issue a single-use confirmation ID."""
    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    address = _resolve_delivery_address(profile, delivery_address)
    cart, items, restaurant, dishes_by_id = _lock_active_cart_and_items(session, user.id)
    validate_restaurant_open(restaurant)

    preview_items: list[PreviewItemSummary] = []
    fingerprint_items: list[dict[str, object]] = []
    line_totals: list[int] = []
    max_prep = 0
    allergen_statuses: list[str] = []

    for item in items:
        dish = dishes_by_id.get(item.dish_id)
        if dish is None:
            raise AppError(
                f"Dish '{item.dish_id}' is no longer available.",
                code="DISH_NOT_FOUND",
                status_code=404,
            )
        if dish.restaurant_id != restaurant.id:
            raise AppError(
                "Cart contains dishes from multiple restaurants.",
                code="CART_RESTAURANT_CONFLICT",
                status_code=409,
            )
        evaluation = validate_dish_for_user(profile, restaurant, dish)
        allergen_statuses.append(evaluation.allergen_status)

        live_price = dish.price
        line_total = live_price * item.quantity
        line_totals.append(line_total)
        max_prep = max(max_prep, dish.prep_minutes)

        preview_items.append(
            PreviewItemSummary(
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=dish.allergens if isinstance(dish.allergens, list) else None,
                quantity=item.quantity,
                unit_price=live_price,
                line_total=line_total,
            )
        )
        fingerprint_items.append(
            {"dish_id": dish.id, "quantity": item.quantity, "unit_price": live_price}
        )

    pricing = calculate_pricing(
        line_totals=line_totals,
        delivery_fee_inr=settings.base_delivery_fee_inr,
        service_fee_inr=settings.service_fee_inr,
    )
    budget_eval = evaluate_budget_and_high_value(
        default_budget=profile.default_budget,
        total_amount=pricing.total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )
    est = estimate_delivery_eta(
        prep_minutes=max_prep,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=profile.lat,
        user_lng=profile.lng,
        user_city=profile.city,
        avg_speed_kmh=settings.eta_avg_speed_kmh,
        fallback_travel_minutes=settings.eta_fallback_travel_minutes,
    )

    fingerprint = compute_cart_fingerprint(
        user_id=str(user.id),
        restaurant_id=restaurant.id,
        items=fingerprint_items,
        subtotal=pricing.subtotal,
        delivery_fee=pricing.delivery_fee,
        service_fee=pricing.service_fee,
        total_amount=pricing.total_amount,
        delivery_address=address,
    )

    # Invalidate older pending confirmations for this cart before issuing a new one.
    invalidate_pending_confirmations(session, cart.id)

    raw_conf_id, conf_hash = generate_confirmation_id()
    now = _utc_now()
    expires_at = now + timedelta(minutes=settings.confirmation_ttl_minutes)

    snapshot = {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": [p.model_dump() for p in preview_items],
        "subtotal": pricing.subtotal,
        "delivery_fee": pricing.delivery_fee,
        "service_fee": pricing.service_fee,
        "quoted_total": pricing.total_amount,
        "delivery_address": address,
        "eta_minutes": est.eta_minutes,
        "eta_basis": est.basis,
    }

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        restaurant_id=restaurant.id,
        confirmation_id_hash=conf_hash,
        cart_fingerprint=fingerprint,
        cart_snapshot=snapshot,
        subtotal=pricing.subtotal,
        delivery_fee=pricing.delivery_fee,
        service_fee=pricing.service_fee,
        quoted_total=pricing.total_amount,
        eta_minutes=est.eta_minutes,
        delivery_address=address,
        saved_budget_at_preview=profile.default_budget,
        requires_budget_override=budget_eval.requires_budget_override,
        requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        status="pending",
        expires_at=expires_at,
        created_at=now,
    )
    session.add(confirmation)
    session.commit()

    allergen_overall_status = (
        "unknown_no_restrictions" if "unknown" in allergen_statuses else "verified_safe"
    )
    allergen_detail = (
        "One or more items have missing allergen metadata (allowed only because your profile has no allergen restrictions)."
        if "unknown" in allergen_statuses
        else "All items verified free of your listed allergens."
    )

    return OrderPreviewResponse(
        confirmation_id=raw_conf_id,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=preview_items,
        subtotal=pricing.subtotal,
        delivery_fee=pricing.delivery_fee,
        service_fee=pricing.service_fee,
        final_total=pricing.total_amount,
        delivery_address=address,
        eta_minutes=est.eta_minutes,
        eta_basis=est.basis,
        dietary_validation=ValidationSummary(
            passed=True,
            status="verified_safe",
            details=f"All items match your '{profile.diet}' dietary preference.",
        ),
        allergen_validation=ValidationSummary(
            passed=True,
            status=allergen_overall_status,
            details=allergen_detail,
        ),
        saved_default_budget=profile.default_budget,
        budget_excess_inr=budget_eval.budget_excess_inr,
        requires_budget_override=budget_eval.requires_budget_override,
        budget_override_approved=False,
        requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        high_value_approved=False,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )


def _lock_user_confirmation(
    session: Session, user_id: uuid.UUID, raw_confirmation_id: str
) -> OrderConfirmation:
    conf_hash = sha256_hex(raw_confirmation_id.strip())
    confirmation = session.execute(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id_hash == conf_hash,
            OrderConfirmation.user_id == user_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if confirmation is None:
        raise AppError(
            "Order confirmation was not found.",
            code="CONFIRMATION_NOT_FOUND",
            status_code=404,
        )
    return confirmation


def _ensure_confirmation_pending_and_unexpired(
    session: Session, confirmation: OrderConfirmation
) -> datetime:
    if confirmation.status == "consumed":
        raise AppError(
            "This confirmation ID has already been used.",
            code="CONFIRMATION_ALREADY_USED",
            status_code=409,
        )
    if confirmation.status == "invalidated":
        raise AppError(
            "This confirmation ID was invalidated because the cart or preview changed. Generate a new preview.",
            code="CONFIRMATION_INVALIDATED",
            status_code=409,
        )
    now = _utc_now()
    if confirmation.status == "expired" or confirmation.expires_at <= now:
        if confirmation.status != "expired":
            confirmation.status = "expired"
            session.commit()
        raise AppError(
            "This confirmation ID has expired. Generate a new preview.",
            code="CONFIRMATION_EXPIRED",
            status_code=409,
        )
    return now


def _verify_live_cart_matches_confirmation(
    session: Session, user: User, confirmation: OrderConfirmation, settings: Settings
) -> tuple[Cart, list[CartItem], Restaurant, dict[str, Dish], int, int, int, int]:
    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    cart, items, restaurant, dishes_by_id = _lock_active_cart_and_items(session, user.id)
    if confirmation.cart_id != cart.id or confirmation.restaurant_id != restaurant.id:
        raise AppError(
            "Your cart changed since this preview was created. Generate a new preview.",
            code="CART_MODIFIED_AFTER_PREVIEW",
            status_code=409,
        )

    validate_restaurant_open(restaurant)

    fingerprint_items: list[dict[str, object]] = []
    line_totals: list[int] = []
    for item in items:
        dish = dishes_by_id.get(item.dish_id)
        if dish is None:
            raise AppError(
                f"Dish '{item.dish_id}' is no longer available.",
                code="DISH_NOT_FOUND",
                status_code=404,
            )
        if dish.restaurant_id != restaurant.id:
            raise AppError(
                "Cart contains dishes from multiple restaurants.",
                code="CART_RESTAURANT_CONFLICT",
                status_code=409,
            )
        validate_dish_for_user(profile, restaurant, dish)
        line_totals.append(dish.price * item.quantity)
        fingerprint_items.append(
            {"dish_id": dish.id, "quantity": item.quantity, "unit_price": dish.price}
        )

    pricing = calculate_pricing(
        line_totals=line_totals,
        delivery_fee_inr=settings.base_delivery_fee_inr,
        service_fee_inr=settings.service_fee_inr,
    )
    address = confirmation.delivery_address or _resolve_delivery_address(profile, None)
    live_fingerprint = compute_cart_fingerprint(
        user_id=str(user.id),
        restaurant_id=restaurant.id,
        items=fingerprint_items,
        subtotal=pricing.subtotal,
        delivery_fee=pricing.delivery_fee,
        service_fee=pricing.service_fee,
        total_amount=pricing.total_amount,
        delivery_address=address,
    )
    if live_fingerprint != confirmation.cart_fingerprint or pricing.total_amount != confirmation.quoted_total:
        confirmation.status = "invalidated"
        session.commit()
        raise AppError(
            "Cart contents or prices changed after preview. Generate a new preview before placing the order.",
            code="CART_MODIFIED_AFTER_PREVIEW",
            status_code=409,
        )

    return (
        cart,
        items,
        restaurant,
        dishes_by_id,
        pricing.subtotal,
        pricing.delivery_fee,
        pricing.service_fee,
        pricing.total_amount,
    )


def approve_budget_override(
    session: Session,
    user: User,
    raw_confirmation_id: str,
    settings: Settings,
) -> ApprovalResponse:
    """Explicitly record per-order budget override approval bound to this confirmation."""
    confirmation = _lock_user_confirmation(session, user.id, raw_confirmation_id)
    now = _ensure_confirmation_pending_and_unexpired(session, confirmation)

    if not confirmation.requires_budget_override:
        raise AppError(
            "This order does not require a budget override approval.",
            code="APPROVAL_NOT_REQUIRED",
            status_code=400,
        )

    _verify_live_cart_matches_confirmation(session, user, confirmation, settings)

    confirmation.budget_override_approved = True
    confirmation.budget_override_approved_at = now
    confirmation.budget_override_approved_total = confirmation.quoted_total
    session.commit()
    session.refresh(confirmation)

    ready = (
        (not confirmation.requires_budget_override or confirmation.budget_override_approved)
        and (not confirmation.requires_high_value_confirm or confirmation.high_value_approved)
    )
    return ApprovalResponse(
        confirmation_status=confirmation.status,
        approval_type="budget_override",
        approved=True,
        approved_at=confirmation.budget_override_approved_at,
        approved_total=confirmation.budget_override_approved_total,
        requires_budget_override=confirmation.requires_budget_override,
        budget_override_approved=confirmation.budget_override_approved,
        requires_high_value_confirm=confirmation.requires_high_value_confirm,
        high_value_approved=confirmation.high_value_approved,
        ready_to_place=ready,
    )


def approve_high_value_order(
    session: Session,
    user: User,
    raw_confirmation_id: str,
    settings: Settings,
) -> ApprovalResponse:
    """Explicitly record independent > ₹2,000 high-value confirmation bound to this confirmation."""
    confirmation = _lock_user_confirmation(session, user.id, raw_confirmation_id)
    now = _ensure_confirmation_pending_and_unexpired(session, confirmation)

    if not confirmation.requires_high_value_confirm:
        raise AppError(
            "This order does not exceed the high-value confirmation threshold.",
            code="APPROVAL_NOT_REQUIRED",
            status_code=400,
        )

    _verify_live_cart_matches_confirmation(session, user, confirmation, settings)

    confirmation.high_value_approved = True
    confirmation.high_value_approved_at = now
    confirmation.high_value_approved_total = confirmation.quoted_total
    session.commit()
    session.refresh(confirmation)

    ready = (
        (not confirmation.requires_budget_override or confirmation.budget_override_approved)
        and (not confirmation.requires_high_value_confirm or confirmation.high_value_approved)
    )
    return ApprovalResponse(
        confirmation_status=confirmation.status,
        approval_type="high_value",
        approved=True,
        approved_at=confirmation.high_value_approved_at,
        approved_total=confirmation.high_value_approved_total,
        requires_budget_override=confirmation.requires_budget_override,
        budget_override_approved=confirmation.budget_override_approved,
        requires_high_value_confirm=confirmation.requires_high_value_confirm,
        high_value_approved=confirmation.high_value_approved,
        ready_to_place=ready,
    )


def place_order(
    session: Session,
    user: User,
    raw_confirmation_id: str,
    settings: Settings,
) -> Order:
    """Atomically verify confirmation, guardrails, and approvals, then place the order."""
    confirmation = _lock_user_confirmation(session, user.id, raw_confirmation_id)
    now = _ensure_confirmation_pending_and_unexpired(session, confirmation)

    (
        cart,
        items,
        restaurant,
        dishes_by_id,
        subtotal,
        delivery_fee,
        service_fee,
        total_amount,
    ) = _verify_live_cart_matches_confirmation(session, user, confirmation, settings)

    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    # Re-evaluate thresholds against current profile budget & config (prevents lowering bypass).
    current_budget_eval = evaluate_budget_and_high_value(
        default_budget=profile.default_budget,
        total_amount=total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )
    needs_budget = confirmation.requires_budget_override or current_budget_eval.requires_budget_override
    needs_high_value = (
        confirmation.requires_high_value_confirm or current_budget_eval.requires_high_value_confirm
    )

    if needs_budget and (
        not confirmation.budget_override_approved
        or confirmation.budget_override_approved_at is None
        or confirmation.budget_override_approved_total != total_amount
    ):
        raise AppError(
            "Explicit server-side budget override approval is required before placing this order.",
            code="BUDGET_OVERRIDE_REQUIRED",
            status_code=409,
            details={
                "saved_default_budget": profile.default_budget,
                "quoted_total": total_amount,
                "budget_excess_inr": current_budget_eval.budget_excess_inr,
            },
        )

    if needs_high_value and (
        not confirmation.high_value_approved
        or confirmation.high_value_approved_at is None
        or confirmation.high_value_approved_total != total_amount
    ):
        raise AppError(
            f"Explicit high-value order confirmation is required for orders exceeding ₹{settings.high_value_order_threshold_inr}.",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            status_code=409,
            details={
                "threshold_inr": settings.high_value_order_threshold_inr,
                "quoted_total": total_amount,
            },
        )

    order_number = f"TWG-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
    estimated_delivery_time = (
        now + timedelta(minutes=confirmation.eta_minutes)
        if confirmation.eta_minutes is not None
        else None
    )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id_ref=confirmation.id,
        order_number=order_number,
        status="PLACED",
        status_updated_at=now,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        total_amount=total_amount,
        delivery_address=confirmation.delivery_address or profile.city or "",
        eta_minutes=confirmation.eta_minutes,
        estimated_delivery_time=estimated_delivery_time,
        budget_override_used=needs_budget,
        high_value_confirmed=needs_high_value,
    )
    session.add(order)
    session.flush()

    for item in items:
        dish = dishes_by_id[item.dish_id]
        session.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name_snapshot=dish.name,
                veg_type_snapshot=dish.veg_type,
                jain_friendly_snapshot=dish.jain_friendly,
                allergens_snapshot=list(dish.allergens) if isinstance(dish.allergens, list) else None,
                quantity=item.quantity,
                unit_price=dish.price,
                total_price=dish.price * item.quantity,
            )
        )

    history = OrderStatusHistory(
        order_id=order.id,
        previous_status=None,
        new_status="PLACED",
        actor="user",
        changed_at=now,
        description="Order placed after confirmation and server-side guardrail verification.",
    )
    session.add(history)
    session.flush()
    event = record_order_event_in_tx(
        session,
        order=order,
        history=history,
        previous_status=None,
        new_status="PLACED",
        actor="user",
        message="Your order has been placed.",
        occurred_at=now,
    )
    event_payload = serialize_order_event(event)

    confirmation.status = "consumed"
    confirmation.consumed_at = now
    cart.status = "converted"

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError(
            "This confirmation ID has already been used.",
            code="CONFIRMATION_ALREADY_USED",
            status_code=409,
        ) from exc

    order_event_broker.publish_after_commit(event_payload)

    return session.execute(
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items),
            joinedload(Order.status_history),
        )
        .where(Order.id == order.id)
    ).unique().scalar_one()
