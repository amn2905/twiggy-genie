"""Parameterized SQLAlchemy query service for restaurants and menus (Phase 1 + Phase 2)."""

from __future__ import annotations

import math

from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.catalog import Dish, Restaurant
from app.models.user import UserProfile
from app.schemas.catalog import RestaurantSummary
from app.utils.eta import EtaEstimate, estimate_delivery_eta
from app.utils.text import normalize_allergen_list


def to_restaurant_summary(
    restaurant: Restaurant, *, eta: EtaEstimate | None = None
) -> RestaurantSummary:
    """Serialize a Restaurant ORM row into RestaurantSummary with optional ETA metadata."""
    base = RestaurantSummary.model_validate(restaurant)
    if eta is None:
        return base
    return base.model_copy(
        update={
            "estimated_eta_minutes": eta.eta_minutes,
            "distance_km": eta.distance_km,
            "eta_basis": eta.basis,
        }
    )


def _total_pages(total_items: int, page_size: int) -> int:
    return math.ceil(total_items / page_size) if total_items > 0 else 0


def _diet_dish_predicate(diet: str):
    cleaned = diet.strip().lower()
    if cleaned == "veg":
        return Dish.veg_type == "veg"
    if cleaned == "jain":
        return (Dish.veg_type == "veg") & Dish.jain_friendly.is_(True)
    if cleaned == "eggetarian":
        return Dish.veg_type.in_(("veg", "egg"))
    if cleaned == "nonveg":
        return Dish.veg_type.in_(("veg", "egg", "nonveg"))
    return Dish.veg_type == "__invalid__"


def _attach_eta(
    restaurant: Restaurant,
    min_prep_minutes: int | None,
    *,
    user_lat: float | None,
    user_lng: float | None,
    user_city: str | None,
    settings: Settings | None,
) -> tuple[int | None, float | None, str | None]:
    if min_prep_minutes is None:
        return None, None, None
    est = estimate_delivery_eta(
        prep_minutes=min_prep_minutes,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=user_lat,
        user_lng=user_lng,
        user_city=user_city or restaurant.city,
        avg_speed_kmh=settings.eta_avg_speed_kmh if settings else 25.0,
        fallback_travel_minutes=settings.eta_fallback_travel_minutes if settings else 15,
    )
    return est.eta_minutes, est.distance_km, est.basis


def list_restaurants(
    session: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    search: str | None = None,
    is_open: bool | None = None,
    price_band: int | None = None,
    min_rating: float | None = None,
    veg_available: bool | None = None,
    jain_available: bool | None = None,
    max_dish_price: int | None = None,
    max_eta_minutes: int | None = None,
    diet: str | None = None,
    profile: UserProfile | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    settings: Settings | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Restaurant, int | None, float | None, str | None]], int, int]:
    """Return filtered, paginated restaurants with optional ETA and dietary checks.

    Preserves all Phase 1 filters and behavior when Phase 2 parameters are omitted.
    """
    stmt: Select[tuple[Restaurant]] = select(Restaurant)

    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if search:
        pattern = f"%{search.strip()}%"
        # Parameterized ILIKE; treats restaurant descriptions strictly as data.
        stmt = stmt.where(
            Restaurant.name.ilike(pattern)
            | Restaurant.cuisine.ilike(pattern)
            | Restaurant.city.ilike(pattern)
        )
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    elif max_eta_minutes is not None or diet is not None or veg_available or jain_available or max_dish_price is not None:
        # Ordering-oriented filters exclude closed restaurants unless explicitly overridden.
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    effective_diet = diet or (profile.diet if profile is not None and (veg_available is None and jain_available is None and max_dish_price is not None) else None)
    user_allergens = normalize_allergen_list(profile.allergens) if profile is not None else []

    dish_filters = [Dish.restaurant_id == Restaurant.id, Dish.is_available.is_(True)]
    needs_dish_exists = False

    if veg_available is True:
        dish_filters.append(Dish.veg_type == "veg")
        needs_dish_exists = True
    if jain_available is True:
        dish_filters.append((Dish.veg_type == "veg") & Dish.jain_friendly.is_(True))
        needs_dish_exists = True
    if max_dish_price is not None:
        dish_filters.append(Dish.price <= max_dish_price)
        needs_dish_exists = True
    if effective_diet is not None:
        dish_filters.append(_diet_dish_predicate(effective_diet))
        needs_dish_exists = True
    if user_allergens and needs_dish_exists:
        dish_filters.append(Dish.allergens.is_not(None))
        dish_filters.append(func.jsonb_typeof(Dish.allergens) == "array")
        for allergen in user_allergens:
            dish_filters.append(~Dish.allergens.contains([allergen]))

    if needs_dish_exists:
        stmt = stmt.where(exists(select(1).where(*dish_filters)))

    ordered_stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())

    eff_lat = user_lat if user_lat is not None else (profile.lat if profile else None)
    eff_lng = user_lng if user_lng is not None else (profile.lng if profile else None)
    eff_city = city or (profile.city if profile else None)

    if max_eta_minutes is None:
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_items = int(session.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        rows = list(session.execute(ordered_stmt.offset(offset).limit(page_size)).scalars().all())
        if not rows:
            return [], total_items, _total_pages(total_items, page_size)

        min_preps = dict(
            session.execute(
                select(Dish.restaurant_id, func.min(Dish.prep_minutes))
                .where(Dish.restaurant_id.in_([r.id for r in rows]), Dish.is_available.is_(True))
                .group_by(Dish.restaurant_id)
            ).all()
        )
        enriched = [
            (r, *_attach_eta(r, min_preps.get(r.id), user_lat=eff_lat, user_lng=eff_lng, user_city=eff_city, settings=settings))
            for r in rows
        ]
        return enriched, total_items, _total_pages(total_items, page_size)

    # When filtering by max_eta_minutes, evaluate ETA against matching dish prep times.
    all_rows = list(session.execute(ordered_stmt).scalars().all())
    if not all_rows:
        return [], 0, 0
    prep_query = select(Dish.restaurant_id, func.min(Dish.prep_minutes)).where(
        Dish.restaurant_id.in_([r.id for r in all_rows]),
        Dish.is_available.is_(True),
    )
    if veg_available is True:
        prep_query = prep_query.where(Dish.veg_type == "veg")
    if jain_available is True:
        prep_query = prep_query.where(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
    if max_dish_price is not None:
        prep_query = prep_query.where(Dish.price <= max_dish_price)
    if effective_diet is not None:
        prep_query = prep_query.where(_diet_dish_predicate(effective_diet))
    if user_allergens:
        prep_query = prep_query.where(
            Dish.allergens.is_not(None),
            func.jsonb_typeof(Dish.allergens) == "array",
        )
        for allergen in user_allergens:
            prep_query = prep_query.where(~Dish.allergens.contains([allergen]))

    min_preps = dict(session.execute(prep_query.group_by(Dish.restaurant_id)).all())

    filtered: list[tuple[Restaurant, int | None, float | None, str | None]] = []
    for r in all_rows:
        eta, dist, basis = _attach_eta(
            r, min_preps.get(r.id), user_lat=eff_lat, user_lng=eff_lng, user_city=eff_city, settings=settings
        )
        if eta is not None and eta <= max_eta_minutes:
            filtered.append((r, eta, dist, basis))

    total_items = len(filtered)
    offset = (page - 1) * page_size
    return filtered[offset : offset + page_size], total_items, _total_pages(total_items, page_size)


def get_restaurant_by_id(session: Session, restaurant_id: str) -> tuple[Restaurant, int]:
    """Fetch a single restaurant and its dish count, raising 404 if absent."""
    cleaned_id = restaurant_id.strip().upper()
    restaurant = session.get(Restaurant, cleaned_id)
    if restaurant is None:
        raise AppError(
            f"Restaurant '{restaurant_id}' was not found.",
            code="RESTAURANT_NOT_FOUND",
            status_code=404,
        )
    dish_count = int(
        session.execute(
            select(func.count(Dish.id)).where(Dish.restaurant_id == restaurant.id)
        ).scalar_one()
    )
    return restaurant, dish_count


def get_restaurant_menu(
    session: Session,
    restaurant_id: str,
    *,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[Restaurant, list[Dish], int, int]:
    """Return filtered menu items for a restaurant.

    Conservative safety behavior:
    - When `exclude_allergens` is provided, dishes with NULL allergen metadata
      are EXCLUDED (never assumed allergen-free).
    - Dietary filters strictly compare non-NULL values (unknown never matches safe).
    """
    restaurant, _ = get_restaurant_by_id(session, restaurant_id)

    stmt: Select[tuple[Dish]] = select(Dish).where(Dish.restaurant_id == restaurant.id)

    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type.strip().lower())
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if diet is not None:
        stmt = stmt.where(_diet_dish_predicate(diet))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level.is_not(None), Dish.spice_level >= min_spice)
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level.is_not(None), Dish.spice_level <= max_spice)

    normalized_exclusions = normalize_allergen_list(exclude_allergens) if exclude_allergens else []
    if normalized_exclusions:
        # Defense-in-depth: require SQL NOT NULL AND jsonb_typeof == 'array' so even
        # externally inserted 'null'::jsonb cannot be misread as allergen-free.
        stmt = stmt.where(
            Dish.allergens.is_not(None),
            func.jsonb_typeof(Dish.allergens) == "array",
        )
        for allergen in normalized_exclusions:
            stmt = stmt.where(~Dish.allergens.contains([allergen]))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_items = int(session.execute(count_stmt).scalar_one())

    offset = (page - 1) * page_size
    dishes = list(
        session.execute(stmt.order_by(Dish.id.asc()).offset(offset).limit(page_size))
        .scalars()
        .all()
    )
    return restaurant, dishes, total_items, _total_pages(total_items, page_size)
