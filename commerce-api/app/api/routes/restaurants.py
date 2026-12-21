"""Restaurant and menu endpoints backed by PostgreSQL (Phase 1 + Phase 2 ETA/dietary)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_optional_current_user
from app.core.config import Settings, get_settings
from app.models.user import User
from app.schemas.auth import DietType
from app.schemas.catalog import DishResponse, MenuResponse, RestaurantDetail, RestaurantSummary
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.services.catalog_service import (
    get_restaurant_by_id,
    get_restaurant_menu,
    list_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])

_RESTAURANT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,16}$"


@router.get("", response_model=PaginatedResponse[RestaurantSummary])
def get_restaurants(
    city: str | None = Query(default=None, min_length=1, max_length=64),
    cuisine: str | None = Query(default=None, min_length=1, max_length=64),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    is_open: bool | None = Query(default=None),
    price_band: int | None = Query(default=None, ge=1, le=4),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    veg_available: bool | None = Query(default=None),
    jain_available: bool | None = Query(default=None),
    max_dish_price: int | None = Query(default=None, gt=0),
    max_eta_minutes: int | None = Query(default=None, gt=0),
    diet: DietType | None = Query(default=None),
    user_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    user_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
    settings: Settings = Depends(get_settings),
) -> PaginatedResponse[RestaurantSummary]:
    """List restaurants from PostgreSQL with Phase 1 + Phase 2 search/ETA filters."""
    enriched_rows, total_items, total_pages = list_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        search=search,
        is_open=is_open,
        price_band=price_band,
        min_rating=min_rating,
        veg_available=veg_available,
        jain_available=jain_available,
        max_dish_price=max_dish_price,
        max_eta_minutes=max_eta_minutes,
        diet=diet,
        profile=current_user.profile if current_user else None,
        user_lat=user_lat,
        user_lng=user_lng,
        settings=settings,
        page=page,
        page_size=page_size,
    )
    items: list[RestaurantSummary] = []
    for row, eta, dist, basis in enriched_rows:
        summary = RestaurantSummary.model_validate(row)
        summary.estimated_eta_minutes = eta
        summary.distance_km = dist
        summary.eta_basis = basis
        items.append(summary)

    return PaginatedResponse[RestaurantSummary](
        items=items,
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


@router.get("/{restaurant_id}", response_model=RestaurantDetail)
def get_restaurant(
    restaurant_id: str = Path(..., pattern=_RESTAURANT_ID_PATTERN),
    db: Session = Depends(get_db),
) -> RestaurantDetail:
    """Return a single restaurant by its original dataset ID (e.g., R001)."""
    restaurant, dish_count = get_restaurant_by_id(db, restaurant_id)
    summary = RestaurantSummary.model_validate(restaurant)
    return RestaurantDetail(
        **summary.model_dump(),
        created_at=restaurant.created_at,
        updated_at=restaurant.updated_at,
        dish_count=dish_count,
    )


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def get_menu(
    restaurant_id: str = Path(..., pattern=_RESTAURANT_ID_PATTERN),
    veg_type: Literal["veg", "egg", "nonveg"] | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    diet: DietType | None = Query(default=None),
    max_price: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: str | None = Query(
        default=None,
        description="Comma-separated allergens to exclude. Dishes with NULL/unknown allergens are conservatively excluded.",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> MenuResponse:
    """Return paginated dishes for a restaurant from PostgreSQL."""
    allergens = (
        [item.strip() for item in exclude_allergens.split(",") if item.strip()]
        if exclude_allergens
        else None
    )
    restaurant, dishes, total_items, total_pages = get_restaurant_menu(
        db,
        restaurant_id,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        diet=diet,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        exclude_allergens=allergens,
        page=page,
        page_size=page_size,
    )
    return MenuResponse(
        restaurant=RestaurantSummary.model_validate(restaurant),
        items=[DishResponse.model_validate(dish) for dish in dishes],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )
