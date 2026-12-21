"""Catalog Pydantic v2 schemas for restaurants and dishes (Phase 1 + Phase 2 ETA)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, computed_field

from app.schemas.common import PaginationMeta


class RestaurantSummary(BaseModel):
    """Restaurant representation returned in collection listings."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str | None
    lat: float
    lng: float
    rating: Decimal
    open_hours: str
    is_open: bool
    price_band: int
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
    eta_basis: str | None = None


class RestaurantDetail(RestaurantSummary):
    """Full restaurant record including timestamps."""

    created_at: datetime
    updated_at: datetime
    dish_count: int = 0


class DishResponse(BaseModel):
    """Dish record preserving unknown metadata as None instead of safe defaults."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str | None
    jain_friendly: bool | None
    spice_level: int | None
    allergens: list[str] | None
    price: int
    prep_minutes: int
    rating: Decimal
    is_available: bool = True

    @computed_field
    @property
    def is_allergen_data_known(self) -> bool:
        """False when allergen metadata is missing/NULL (must be treated conservatively)."""
        return self.allergens is not None

    @computed_field
    @property
    def is_diet_data_known(self) -> bool:
        """False when dietary classification is missing/NULL."""
        return self.veg_type is not None


class MenuResponse(BaseModel):
    """Paginated menu response scoped to a single restaurant."""

    restaurant: RestaurantSummary
    items: list[DishResponse]
    pagination: PaginationMeta
