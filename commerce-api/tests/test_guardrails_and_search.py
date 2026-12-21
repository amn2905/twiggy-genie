"""Phase 2 tests: central guardrails engine, ETA calculation, and enhanced restaurant search."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.catalog import Dish, Restaurant
from app.models.user import UserProfile
from app.services.dataset_importer import import_dataset
from app.services.guardrails import (
    evaluate_budget_and_high_value,
    validate_dish_for_user,
)
from app.utils.eta import estimate_delivery_eta
from tests.conftest import OFFICIAL_DATASET_PATH


def _restaurant(*, is_open: bool = True) -> Restaurant:
    return Restaurant(
        id="R700",
        name="Guardrail Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Test kitchen",
        lat=12.97,
        lng=77.59,
        rating=Decimal("4.5"),
        open_hours="10:00-23:00",
        is_open=is_open,
        price_band=2,
    )


def _dish(**overrides) -> Dish:
    defaults = dict(
        id="D7001",
        restaurant_id="R700",
        name="Sample Dish",
        veg_type="veg",
        jain_friendly=False,
        spice_level=2,
        allergens=[],
        price=200,
        prep_minutes=15,
        rating=Decimal("4.2"),
        is_available=True,
    )
    defaults.update(overrides)
    return Dish(**defaults)


def _profile(diet: str = "veg", allergens: list[str] | None = None, budget: int | None = 500) -> UserProfile:
    return UserProfile(diet=diet, allergens=allergens or [], default_budget=budget)


def test_dietary_guardrails_all_four_diets_and_unknown() -> None:
    rest = _restaurant()

    # veg user + nonveg dish -> reject
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("veg"), rest, _dish(veg_type="nonveg"))
    assert exc.value.code == "DIETARY_VIOLATION"

    # veg user + egg dish -> reject
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("veg"), rest, _dish(veg_type="egg"))
    assert exc.value.code == "DIETARY_VIOLATION"

    # jain user + non-jain veg dish -> reject
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("jain"), rest, _dish(veg_type="veg", jain_friendly=False))
    assert exc.value.code == "DIETARY_VIOLATION"

    # jain user + unknown jain_friendly -> reject
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("jain"), rest, _dish(veg_type="veg", jain_friendly=None))
    assert exc.value.code == "DIETARY_DATA_UNKNOWN"

    # jain user + jain veg dish -> pass
    res_jain = validate_dish_for_user(_profile("jain"), rest, _dish(veg_type="veg", jain_friendly=True))
    assert res_jain.diet_ok is True

    # eggetarian user allows veg and egg, rejects nonveg
    assert validate_dish_for_user(_profile("eggetarian"), rest, _dish(veg_type="veg")).diet_ok is True
    assert validate_dish_for_user(_profile("eggetarian"), rest, _dish(veg_type="egg", allergens=["egg"])).diet_ok is True
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("eggetarian"), rest, _dish(veg_type="nonveg"))
    assert exc.value.code == "DIETARY_VIOLATION"

    # unknown veg_type -> reject even for nonveg user
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("nonveg"), rest, _dish(veg_type=None))
    assert exc.value.code == "DIETARY_DATA_UNKNOWN"


def test_allergen_guardrails_including_unknown_and_hidden_egg() -> None:
    rest = _restaurant()

    # Peanut allergy + peanut-containing dish -> reject
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("veg", ["peanuts"]), rest, _dish(allergens=["peanut", "dairy"]))
    assert exc.value.code == "ALLERGEN_VIOLATION"

    # nonveg dish carrying hidden egg allergen -> reject for egg-allergic user
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(
            _profile("nonveg", ["egg"]),
            rest,
            _dish(name="Chicken Kathi Roll", veg_type="nonveg", allergens=["gluten", "egg"]),
        )
    assert exc.value.code == "ALLERGEN_VIOLATION"

    # Unknown allergen metadata (None) -> conservative reject when user has allergies
    with pytest.raises(AppError) as exc:
        validate_dish_for_user(_profile("veg", ["peanut"]), rest, _dish(allergens=None))
    assert exc.value.code == "ALLERGEN_DATA_UNKNOWN"

    # Unknown allergen metadata for user with NO allergies -> allowed, status marked 'unknown'
    res = validate_dish_for_user(_profile("veg", []), rest, _dish(allergens=None))
    assert res.allergen_ok is True
    assert res.allergen_status == "unknown"


def test_budget_and_high_value_independent_evaluation() -> None:
    under_both = evaluate_budget_and_high_value(
        default_budget=500, total_amount=400, high_value_threshold_inr=2000
    )
    assert under_both.requires_budget_override is False
    assert under_both.requires_high_value_confirm is False

    budget_only = evaluate_budget_and_high_value(
        default_budget=500, total_amount=850, high_value_threshold_inr=2000
    )
    assert budget_only.requires_budget_override is True
    assert budget_only.budget_excess_inr == 350
    assert budget_only.requires_high_value_confirm is False

    high_only = evaluate_budget_and_high_value(
        default_budget=None, total_amount=2200, high_value_threshold_inr=2000
    )
    assert high_only.requires_budget_override is False
    assert high_only.requires_high_value_confirm is True

    both = evaluate_budget_and_high_value(
        default_budget=400, total_amount=2500, high_value_threshold_inr=2000
    )
    assert both.requires_budget_override is True
    assert both.budget_excess_inr == 2100
    assert both.requires_high_value_confirm is True


def test_eta_basis_transparency_and_enhanced_restaurant_search(
    api_client: TestClient, db_session: Session
) -> None:
    # Exact coordinates vs city centroid fallback vs unknown city fallback
    est_coord = estimate_delivery_eta(
        prep_minutes=15,
        restaurant_lat=12.97,
        restaurant_lng=77.59,
        user_lat=12.97,
        user_lng=77.60,
    )
    assert est_coord.basis == "coordinates"
    assert est_coord.distance_km is not None

    est_city = estimate_delivery_eta(
        prep_minutes=15,
        restaurant_lat=12.97,
        restaurant_lng=77.59,
        user_city="Bengaluru",
    )
    assert est_city.basis == "city_centroid_fallback"
    assert est_city.distance_km is not None

    est_fallback = estimate_delivery_eta(
        prep_minutes=15,
        restaurant_lat=12.97,
        restaurant_lng=77.59,
        user_city="Lucknow",
    )
    assert est_fallback.basis == "default_fallback"
    assert est_fallback.distance_km is None
    assert est_fallback.eta_minutes == 30

    import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="json")

    # Enhanced search with dietary/Jain/price/ETA excludes closed restaurants automatically.
    res = api_client.get(
        "/api/restaurants?city=Bengaluru&jain_available=true&max_dish_price=300&max_eta_minutes=35"
    )
    assert res.status_code == 200
    body = res.json()
    assert body["pagination"]["total_items"] > 0
    assert all(r["is_open"] is True for r in body["items"])
    assert all(r["estimated_eta_minutes"] is not None and r["estimated_eta_minutes"] <= 35 for r in body["items"])
    assert all(r["eta_basis"] == "city_centroid_fallback" for r in body["items"])
