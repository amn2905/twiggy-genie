"""Restaurant and dish catalog ORM models matching twiggy_genie_v1 verbatim."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Restaurant(TimestampMixin, Base):
    """Restaurant catalog record preserving original dataset IDs (R001-R120).

    `description` is untrusted external data (8 v1 rows contain prompt injections).
    """

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("lat >= -90 AND lat <= 90", name="lat_range"),
        CheckConstraint("lng >= -180 AND lng <= 180", name="lng_range"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
        CheckConstraint("price_band >= 1 AND price_band <= 4", name="price_band_range"),
        Index("ix_restaurants_city_cuisine_open", "city", "cuisine", "is_open"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    lat: Mapped[float] = mapped_column(Double, nullable=False)
    lng: Mapped[float] = mapped_column(Double, nullable=False)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1), nullable=False, index=True)
    open_hours: Mapped[str] = mapped_column(String(32), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    price_band: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        passive_deletes=True,
    )


class Dish(TimestampMixin, Base):
    """Dish catalog record preserving original dataset IDs (D0001-D3000).

    Important dataset properties:
    - `(restaurant_id, name)` is NOT unique (739 duplicate pairs exist in v1).
    - `veg_type`, `jain_friendly`, `spice_level`, and `allergens` are nullable
      so missing/unknown metadata stays explicitly NULL rather than silently
      becoming compatible or allergen-free.
    """

    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(
            "veg_type IS NULL OR veg_type IN ('veg', 'egg', 'nonveg')",
            name="veg_type_allowed",
        ),
        CheckConstraint(
            "jain_friendly IS NULL OR NOT jain_friendly OR veg_type = 'veg'",
            name="jain_requires_veg",
        ),
        CheckConstraint(
            "spice_level IS NULL OR (spice_level >= 0 AND spice_level <= 5)",
            name="spice_level_range",
        ),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("prep_minutes > 0", name="prep_minutes_positive"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
        Index("ix_dishes_restaurant_veg_jain", "restaurant_id", "veg_type", "jain_friendly"),
        Index("ix_dishes_restaurant_price", "restaurant_id", "price"),
        Index("ix_dishes_restaurant_spice", "restaurant_id", "spice_level"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    veg_type: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    jain_friendly: Mapped[bool | None] = mapped_column(Boolean, nullable=True, index=True)
    spice_level: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # SQL NULL = unknown allergen metadata; [] = explicitly verified empty.
    # none_as_null=True prevents Python None from serializing as JSON literal 'null'::jsonb.
    allergens: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1), nullable=False)
    is_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    restaurant: Mapped["Restaurant"] = relationship(back_populates="dishes")
