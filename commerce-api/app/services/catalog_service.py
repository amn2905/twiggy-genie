"""Parameterized SQLAlchemy query service for restaurants and menus."""

from __future__ import annotations

import math

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.catalog import Dish, Restaurant
from app.utils.text import normalize_allergen_list


def _total_pages(total_items: int, page_size: int) -> int:
    return math.ceil(total_items / page_size) if total_items > 0 else 0


def list_restaurants(
    session: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    search: str | None = None,
    is_open: bool | None = None,
    price_band: int | None = None,
    min_rating: float | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Restaurant], int, int]:
    """Return filtered, paginated restaurants from PostgreSQL."""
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
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_items = int(session.execute(count_stmt).scalar_one())

    offset = (page - 1) * page_size
    rows = list(
        session.execute(
            stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return rows, total_items, _total_pages(total_items, page_size)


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
        session.execute(
            stmt.order_by(Dish.id.asc()).offset(offset).limit(page_size)
        )
        .scalars()
        .all()
    )
    return restaurant, dishes, total_items, _total_pages(total_items, page_size)
