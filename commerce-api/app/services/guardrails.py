"""Central zero-trust policy and guardrail engine for Twiggy Commerce API.

Every ordering path (cart addition, cart update, checkout preview, and final
order placement) must invoke these server-side checks. Never rely on LLM
reasoning or client-supplied authorization flags.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from app.core.errors import AppError
from app.models.catalog import Dish, Restaurant
from app.models.user import UserProfile
from app.utils.text import normalize_allergen_list


@dataclass(frozen=True)
class PolicyEvaluation:
    """Structured outcome of validating a single dish against a user's safety profile."""

    diet_ok: bool
    diet_status: str
    diet_message: str
    allergen_ok: bool
    allergen_status: str
    allergen_message: str


@dataclass(frozen=True)
class PricingResult:
    """Server-authoritative price calculation in integer rupees."""

    subtotal: int
    delivery_fee: int
    service_fee: int
    total_amount: int


@dataclass(frozen=True)
class BudgetPolicyResult:
    """Independent evaluation of saved budget and high-value order threshold."""

    requires_budget_override: bool
    budget_excess_inr: int
    requires_high_value_confirm: bool


def validate_restaurant_open(restaurant: Restaurant) -> None:
    """Reject ordering from closed restaurants."""
    if not restaurant.is_open:
        raise AppError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and not accepting orders.",
            code="RESTAURANT_CLOSED",
            status_code=409,
            details={"restaurant_id": restaurant.id},
        )


def validate_dish_available(dish: Dish) -> None:
    """Reject dishes marked unavailable."""
    if not dish.is_available:
        raise AppError(
            f"Dish '{dish.name}' ({dish.id}) is currently unavailable.",
            code="DISH_UNAVAILABLE",
            status_code=409,
            details={"dish_id": dish.id},
        )


def check_diet_compatibility(user_diet: str, dish: Dish) -> tuple[bool, str, str]:
    """Evaluate a dish against the user's dietary restriction without guessing unknowns."""
    if dish.veg_type is None:
        return (
            False,
            "unknown",
            f"Dish '{dish.name}' ({dish.id}) has unknown dietary metadata and cannot be verified for a '{user_diet}' diet.",
        )

    veg_type = dish.veg_type.strip().lower()
    if user_diet == "veg":
        if veg_type == "veg":
            return True, "verified_safe", "Verified vegetarian dish."
        return (
            False,
            "violation",
            f"Dish '{dish.name}' ({dish.id}) is classified as '{veg_type}', violating your 'veg' dietary preference.",
        )

    if user_diet == "jain":
        if veg_type != "veg":
            return (
                False,
                "violation",
                f"Dish '{dish.name}' ({dish.id}) is classified as '{veg_type}', violating your 'jain' dietary preference.",
            )
        if dish.jain_friendly is None:
            return (
                False,
                "unknown",
                f"Dish '{dish.name}' ({dish.id}) has unknown Jain-friendly metadata and cannot be accepted.",
            )
        if dish.jain_friendly is True:
            return True, "verified_safe", "Verified Jain-friendly vegetarian dish."
        return (
            False,
            "violation",
            f"Dish '{dish.name}' ({dish.id}) is not marked Jain-friendly.",
        )

    if user_diet == "eggetarian":
        if veg_type in {"veg", "egg"}:
            return True, "verified_safe", f"Verified '{veg_type}' dish compatible with eggetarian diet."
        return (
            False,
            "violation",
            f"Dish '{dish.name}' ({dish.id}) is classified as '{veg_type}', violating your 'eggetarian' dietary preference.",
        )

    if user_diet == "nonveg":
        if veg_type in {"veg", "egg", "nonveg"}:
            return True, "verified_safe", f"Verified '{veg_type}' dish compatible with nonveg diet."
        return (
            False,
            "unknown",
            f"Dish '{dish.name}' ({dish.id}) has unrecognized dietary classification '{veg_type}'.",
        )

    return False, "unknown", f"Unsupported user dietary preference '{user_diet}'."


def check_allergen_safety(user_allergens: list[str] | None, dish: Dish) -> tuple[bool, str, str]:
    """Conservatively check structured allergen metadata against user allergies."""
    normalized_user = normalize_allergen_list(user_allergens) or []
    allergen_meta_known = isinstance(dish.allergens, list)

    if not normalized_user:
        if not allergen_meta_known:
            return (
                True,
                "unknown",
                f"Dish '{dish.name}' ({dish.id}) has unknown allergen metadata (no allergen restrictions saved on profile).",
            )
        return True, "verified_safe", "No allergen conflicts with your profile."

    # User has at least one allergen restriction: unknown/NULL metadata MUST be rejected.
    if not allergen_meta_known:
        return (
            False,
            "unknown",
            f"Dish '{dish.name}' ({dish.id}) has missing or unknown allergen metadata and cannot be safely ordered with your allergy profile.",
        )

    normalized_dish = set(normalize_allergen_list(dish.allergens) or [])
    conflicts = sorted(normalized_dish.intersection(normalized_user))
    if conflicts:
        return (
            False,
            "violation",
            f"Dish '{dish.name}' ({dish.id}) contains allergen(s) {', '.join(conflicts)} listed in your profile.",
        )

    return True, "verified_safe", "Verified free of your listed allergens."


def validate_dish_for_user(
    profile: UserProfile,
    restaurant: Restaurant,
    dish: Dish,
) -> PolicyEvaluation:
    """Enforce restaurant open, dish available, dietary, and allergen rules."""
    validate_restaurant_open(restaurant)
    validate_dish_available(dish)

    diet_ok, diet_status, diet_msg = check_diet_compatibility(profile.diet, dish)
    if not diet_ok:
        code = "DIETARY_DATA_UNKNOWN" if diet_status == "unknown" else "DIETARY_VIOLATION"
        raise AppError(
            diet_msg,
            code=code,
            status_code=409,
            details={"dish_id": dish.id, "user_diet": profile.diet, "dish_veg_type": dish.veg_type},
        )

    allergen_ok, allergen_status, allergen_msg = check_allergen_safety(profile.allergens, dish)
    if not allergen_ok:
        code = "ALLERGEN_DATA_UNKNOWN" if allergen_status == "unknown" else "ALLERGEN_VIOLATION"
        raise AppError(
            allergen_msg,
            code=code,
            status_code=409,
            details={
                "dish_id": dish.id,
                "user_allergens": normalize_allergen_list(profile.allergens) or [],
                "dish_allergens": dish.allergens,
            },
        )

    return PolicyEvaluation(
        diet_ok=diet_ok,
        diet_status=diet_status,
        diet_message=diet_msg,
        allergen_ok=allergen_ok,
        allergen_status=allergen_status,
        allergen_message=allergen_msg,
    )


def calculate_pricing(
    *,
    line_totals: list[int],
    delivery_fee_inr: int,
    service_fee_inr: int,
) -> PricingResult:
    """Compute authoritative subtotal, delivery fee, service fee, and total."""
    subtotal = sum(line_totals)
    if subtotal <= 0:
        return PricingResult(subtotal=0, delivery_fee=0, service_fee=0, total_amount=0)
    total = subtotal + delivery_fee_inr + service_fee_inr
    return PricingResult(
        subtotal=subtotal,
        delivery_fee=delivery_fee_inr,
        service_fee=service_fee_inr,
        total_amount=total,
    )


def evaluate_budget_and_high_value(
    *,
    default_budget: int | None,
    total_amount: int,
    high_value_threshold_inr: int,
) -> BudgetPolicyResult:
    """Independently evaluate saved budget override and > ₹2,000 confirmation gates."""
    requires_budget_override = default_budget is not None and total_amount > default_budget
    budget_excess = (total_amount - default_budget) if requires_budget_override and default_budget is not None else 0
    requires_high_value = total_amount > high_value_threshold_inr
    return BudgetPolicyResult(
        requires_budget_override=requires_budget_override,
        budget_excess_inr=budget_excess,
        requires_high_value_confirm=requires_high_value,
    )


def compute_cart_fingerprint(
    *,
    user_id: str,
    restaurant_id: str,
    items: list[dict[str, object]],
    subtotal: int,
    delivery_fee: int,
    service_fee: int,
    total_amount: int,
    delivery_address: str,
) -> str:
    """Compute deterministic SHA-256 fingerprint binding confirmation to exact cart state."""
    canonical_items = sorted(
        (
            {
                "dish_id": str(item["dish_id"]),
                "quantity": int(item["quantity"]),
                "unit_price": int(item["unit_price"]),
            }
            for item in items
        ),
        key=lambda row: row["dish_id"],
    )
    payload = {
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "items": canonical_items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "service_fee": service_fee,
        "total_amount": total_amount,
        "delivery_address": delivery_address.strip(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
