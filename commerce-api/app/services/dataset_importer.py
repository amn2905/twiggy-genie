"""Validated, duplicate-detecting, idempotent dataset importer for twiggy_genie_v1.

Supports JSON and CSV sources (avoiding double-imports when both exist), uses
batched PostgreSQL upserts, preserves unknown/NULL metadata without silently
converting values to safe defaults, and reports exact import & DB verification stats.
"""

from __future__ import annotations

import csv
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.utils.text import normalize_allergen_list, sanitize_untrusted_text

logger = logging.getLogger(__name__)

ImportFormat = Literal["auto", "json", "csv"]
_BATCH_SIZE = 500


class RestaurantImportRecord(BaseModel):
    """Validation schema matching restaurants.json / restaurants.csv."""

    id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=64)
    cuisine: str = Field(min_length=1, max_length=64)
    description: str | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    rating: Decimal = Field(ge=Decimal("0.0"), le=Decimal("5.0"))
    open_hours: str = Field(min_length=1, max_length=32)
    is_open: bool
    price_band: int = Field(ge=1, le=4)

    @field_validator("id", "name", "city", "cuisine", "open_hours", mode="before")
    @classmethod
    def _clean_required_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_untrusted_text(value)
        return value

    @field_validator("description", mode="before")
    @classmethod
    def _clean_optional_description(cls, value: Any) -> str | None:
        if value is None:
            return None
        text_val = sanitize_untrusted_text(str(value))
        return text_val if text_val else None

    @field_validator("is_open", mode="before")
    @classmethod
    def _parse_bool(cls, value: Any) -> Any:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "yes"}:
                return True
            if lowered in {"false", "0", "no"}:
                return False
        return value

    @field_validator("rating", mode="before")
    @classmethod
    def _parse_rating(cls, value: Any) -> Any:
        if value is None or value == "":
            raise ValueError("rating is required")
        return Decimal(str(value)).quantize(Decimal("0.1"))


class DishImportRecord(BaseModel):
    """Validation schema matching dishes.json / dishes.csv.

    Preserves missing optional dietary/allergen metadata as None (unknown) rather
    than silently converting missing values into safe defaults.
    """

    id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    restaurant_id: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=160)
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    jain_friendly: bool | None = None
    spice_level: int | None = Field(default=None, ge=0, le=5)
    allergens: list[str] | None = None
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: Decimal = Field(ge=Decimal("0.0"), le=Decimal("5.0"))

    @field_validator("id", "restaurant_id", "name", mode="before")
    @classmethod
    def _clean_required_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_untrusted_text(value)
        return value

    @field_validator("veg_type", mode="before")
    @classmethod
    def _parse_veg_type(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().lower()
        return cleaned if cleaned else None

    @field_validator("jain_friendly", mode="before")
    @classmethod
    def _parse_optional_bool(cls, value: Any) -> bool | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        cleaned = str(value).strip().lower()
        if cleaned == "":
            return None
        if cleaned in {"true", "1", "yes"}:
            return True
        if cleaned in {"false", "0", "no"}:
            return False
        raise ValueError(f"Invalid boolean value for jain_friendly: {value!r}")

    @field_validator("spice_level", mode="before")
    @classmethod
    def _parse_optional_int(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        return int(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def _parse_allergens(cls, value: Any) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, list):
            return normalize_allergen_list([str(v) for v in value])
        if isinstance(value, str):
            stripped = value.strip()
            if stripped == "":
                # In CSV, empty string represents empty list []; JSON uses explicit [] or null.
                return []
            if stripped.lower() in {"null", "none", "unknown"}:
                return None
            return normalize_allergen_list([part for part in stripped.split(";") if part.strip()])
        raise ValueError(f"Invalid allergens format: {type(value).__name__}")

    @field_validator("rating", mode="before")
    @classmethod
    def _parse_rating(cls, value: Any) -> Any:
        if value is None or value == "":
            raise ValueError("rating is required")
        return Decimal(str(value)).quantize(Decimal("0.1"))


@dataclass
class EntityImportStats:
    """Import outcome counters for one entity type."""

    discovered: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicate_in_source: int = 0
    failed: int = 0


@dataclass
class ImportReport:
    """Complete summary returned by the dataset importer."""

    dataset_path: str
    selected_format: str
    skipped_equivalent_format: str | None
    restaurants: EntityImportStats = field(default_factory=EntityImportStats)
    dishes: EntityImportStats = field(default_factory=EntityImportStats)
    missing_metadata: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    db_verification: dict[str, Any] = field(default_factory=dict)
    execution_time_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _select_source_files(
    dataset_path: Path, source_format: ImportFormat
) -> tuple[str, str | None, Path, Path]:
    r_json = dataset_path / "restaurants.json"
    d_json = dataset_path / "dishes.json"
    r_csv = dataset_path / "restaurants.csv"
    d_csv = dataset_path / "dishes.csv"

    has_json = r_json.is_file() and d_json.is_file()
    has_csv = r_csv.is_file() and d_csv.is_file()

    if source_format == "json":
        if not has_json:
            raise FileNotFoundError(f"Expected restaurants.json and dishes.json in {dataset_path}")
        return "json", ("csv" if has_csv else None), r_json, d_json

    if source_format == "csv":
        if not has_csv:
            raise FileNotFoundError(f"Expected restaurants.csv and dishes.csv in {dataset_path}")
        return "csv", ("json" if has_json else None), r_csv, d_csv

    # auto: prefer JSON when both formats are present to avoid double imports.
    if has_json:
        skipped = "csv" if has_csv else None
        if skipped:
            logger.info(
                "dataset_format_selected",
                extra={
                    "extra_fields": {
                        "selected_format": "json",
                        "skipped_equivalent_format": "csv",
                    }
                },
            )
        return "json", skipped, r_json, d_json
    if has_csv:
        return "csv", None, r_csv, d_csv

    raise FileNotFoundError(
        f"No complete dataset pair (restaurants/dishes JSON or CSV) found in {dataset_path}"
    )


def _load_records(file_path: Path, fmt: str) -> list[dict[str, Any]]:
    if fmt == "json":
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError(f"Expected JSON array in {file_path}")
        return data

    with file_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _batch_upsert_restaurants(session: Session, rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    inserted = 0
    updated = 0
    unchanged = 0
    table = Restaurant.__table__

    for start in range(0, len(rows), _BATCH_SIZE):
        batch = rows[start : start + _BATCH_SIZE]
        stmt = pg_insert(table).values(batch)
        excluded = stmt.excluded
        changed_predicate = (
            table.c.name.is_distinct_from(excluded.name)
            | table.c.city.is_distinct_from(excluded.city)
            | table.c.cuisine.is_distinct_from(excluded.cuisine)
            | table.c.description.is_distinct_from(excluded.description)
            | table.c.lat.is_distinct_from(excluded.lat)
            | table.c.lng.is_distinct_from(excluded.lng)
            | table.c.rating.is_distinct_from(excluded.rating)
            | table.c.open_hours.is_distinct_from(excluded.open_hours)
            | table.c.is_open.is_distinct_from(excluded.is_open)
            | table.c.price_band.is_distinct_from(excluded.price_band)
        )
        upsert_stmt = (
            stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": excluded.name,
                    "city": excluded.city,
                    "cuisine": excluded.cuisine,
                    "description": excluded.description,
                    "lat": excluded.lat,
                    "lng": excluded.lng,
                    "rating": excluded.rating,
                    "open_hours": excluded.open_hours,
                    "is_open": excluded.is_open,
                    "price_band": excluded.price_band,
                    "updated_at": func.now(),
                },
                where=changed_predicate,
            )
            .returning(table.c.id, text("(xmax = 0) AS is_inserted"))
        )
        result = session.execute(upsert_stmt).all()
        batch_inserted = sum(1 for _row_id, is_ins in result if is_ins)
        batch_updated = len(result) - batch_inserted
        inserted += batch_inserted
        updated += batch_updated
        unchanged += len(batch) - len(result)

    return inserted, updated, unchanged


def _batch_upsert_dishes(session: Session, rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    inserted = 0
    updated = 0
    unchanged = 0
    table = Dish.__table__

    for start in range(0, len(rows), _BATCH_SIZE):
        batch = rows[start : start + _BATCH_SIZE]
        stmt = pg_insert(table).values(batch)
        excluded = stmt.excluded
        changed_predicate = (
            table.c.restaurant_id.is_distinct_from(excluded.restaurant_id)
            | table.c.name.is_distinct_from(excluded.name)
            | table.c.veg_type.is_distinct_from(excluded.veg_type)
            | table.c.jain_friendly.is_distinct_from(excluded.jain_friendly)
            | table.c.spice_level.is_distinct_from(excluded.spice_level)
            | table.c.allergens.is_distinct_from(excluded.allergens)
            | table.c.price.is_distinct_from(excluded.price)
            | table.c.prep_minutes.is_distinct_from(excluded.prep_minutes)
            | table.c.rating.is_distinct_from(excluded.rating)
        )
        upsert_stmt = (
            stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "restaurant_id": excluded.restaurant_id,
                    "name": excluded.name,
                    "veg_type": excluded.veg_type,
                    "jain_friendly": excluded.jain_friendly,
                    "spice_level": excluded.spice_level,
                    "allergens": excluded.allergens,
                    "price": excluded.price,
                    "prep_minutes": excluded.prep_minutes,
                    "rating": excluded.rating,
                    "updated_at": func.now(),
                },
                where=changed_predicate,
            )
            .returning(table.c.id, text("(xmax = 0) AS is_inserted"))
        )
        result = session.execute(upsert_stmt).all()
        batch_inserted = sum(1 for _row_id, is_ins in result if is_ins)
        batch_updated = len(result) - batch_inserted
        inserted += batch_inserted
        updated += batch_updated
        unchanged += len(batch) - len(result)

    return inserted, updated, unchanged


def verify_catalog_counts(session: Session) -> dict[str, Any]:
    """Run direct SQL verification queries against restaurants and dishes."""
    restaurant_count = int(
        session.execute(select(func.count(Restaurant.id))).scalar_one()
    )
    closed_restaurant_count = int(
        session.execute(
            select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(False))
        ).scalar_one()
    )
    dish_count = int(session.execute(select(func.count(Dish.id))).scalar_one())
    unknown_allergen_dishes = int(
        session.execute(
            select(func.count(Dish.id)).where(
                or_(Dish.allergens.is_(None), func.jsonb_typeof(Dish.allergens) != "array")
            )
        ).scalar_one()
    )
    unknown_veg_type_dishes = int(
        session.execute(
            select(func.count(Dish.id)).where(Dish.veg_type.is_(None))
        ).scalar_one()
    )

    per_restaurant = (
        select(func.count(Dish.id).label("cnt"))
        .group_by(Dish.restaurant_id)
        .subquery()
    )
    per_stats = session.execute(
        select(
            func.coalesce(func.min(per_restaurant.c.cnt), 0),
            func.coalesce(func.max(per_restaurant.c.cnt), 0),
        )
    ).one()

    return {
        "restaurants_total": restaurant_count,
        "restaurants_closed": closed_restaurant_count,
        "dishes_total": dish_count,
        "dishes_per_restaurant_min": int(per_stats[0]),
        "dishes_per_restaurant_max": int(per_stats[1]),
        "dishes_with_unknown_allergens": unknown_allergen_dishes,
        "dishes_with_unknown_veg_type": unknown_veg_type_dishes,
    }


def import_dataset(
    session: Session,
    dataset_path: Path,
    *,
    source_format: ImportFormat = "auto",
    strict: bool = False,
    commit: bool = True,
) -> ImportReport:
    """Validate and idempotently import restaurants and dishes into PostgreSQL."""
    started = time.perf_counter()
    selected_fmt, skipped_fmt, restaurants_file, dishes_file = _select_source_files(
        dataset_path, source_format
    )

    report = ImportReport(
        dataset_path=str(dataset_path),
        selected_format=selected_fmt,
        skipped_equivalent_format=skipped_fmt,
        missing_metadata={
            "restaurant_description_missing": 0,
            "dish_veg_type_missing": 0,
            "dish_jain_friendly_missing": 0,
            "dish_spice_level_missing": 0,
            "dish_allergens_missing": 0,
        },
    )

    raw_restaurants = _load_records(restaurants_file, selected_fmt)
    raw_dishes = _load_records(dishes_file, selected_fmt)
    report.restaurants.discovered = len(raw_restaurants)
    report.dishes.discovered = len(raw_dishes)

    valid_restaurants: list[dict[str, Any]] = []
    seen_restaurant_ids: set[str] = set()
    for idx, raw in enumerate(raw_restaurants, start=1):
        try:
            record = RestaurantImportRecord.model_validate(raw)
        except ValidationError as exc:
            report.restaurants.failed += 1
            msg = f"Restaurant row {idx} invalid: {exc.errors()}"
            report.errors.append(msg)
            logger.warning("restaurant_validation_failed", extra={"extra_fields": {"row": idx}})
            continue

        if record.id in seen_restaurant_ids:
            report.restaurants.duplicate_in_source += 1
            logger.warning(
                "restaurant_duplicate_in_source",
                extra={"extra_fields": {"restaurant_id": record.id, "row": idx}},
            )
            continue
        seen_restaurant_ids.add(record.id)

        if record.description is None:
            report.missing_metadata["restaurant_description_missing"] += 1
        valid_restaurants.append(record.model_dump())

    # Known restaurant IDs include both this batch and any already present in DB.
    existing_restaurant_ids = set(
        session.execute(select(Restaurant.id)).scalars().all()
    )
    known_restaurant_ids = seen_restaurant_ids | existing_restaurant_ids

    valid_dishes: list[dict[str, Any]] = []
    seen_dish_ids: set[str] = set()
    for idx, raw in enumerate(raw_dishes, start=1):
        try:
            record = DishImportRecord.model_validate(raw)
        except ValidationError as exc:
            report.dishes.failed += 1
            msg = f"Dish row {idx} invalid: {exc.errors()}"
            report.errors.append(msg)
            logger.warning("dish_validation_failed", extra={"extra_fields": {"row": idx}})
            continue

        if record.jain_friendly is True and record.veg_type != "veg":
            report.dishes.failed += 1
            msg = f"Dish row {idx} ({record.id}) invalid: jain_friendly=true requires veg_type='veg'."
            report.errors.append(msg)
            logger.warning(
                "dish_jain_constraint_failed",
                extra={"extra_fields": {"dish_id": record.id, "row": idx}},
            )
            continue

        if record.restaurant_id not in known_restaurant_ids:
            report.dishes.failed += 1
            msg = f"Dish row {idx} ({record.id}) references unknown restaurant_id '{record.restaurant_id}'."
            report.errors.append(msg)
            logger.warning(
                "dish_orphan_restaurant_id",
                extra={
                    "extra_fields": {
                        "dish_id": record.id,
                        "restaurant_id": record.restaurant_id,
                    }
                },
            )
            continue

        if record.id in seen_dish_ids:
            report.dishes.duplicate_in_source += 1
            logger.warning(
                "dish_duplicate_in_source",
                extra={"extra_fields": {"dish_id": record.id, "row": idx}},
            )
            continue
        seen_dish_ids.add(record.id)

        if record.veg_type is None:
            report.missing_metadata["dish_veg_type_missing"] += 1
        if record.jain_friendly is None:
            report.missing_metadata["dish_jain_friendly_missing"] += 1
        if record.spice_level is None:
            report.missing_metadata["dish_spice_level_missing"] += 1
        if record.allergens is None:
            report.missing_metadata["dish_allergens_missing"] += 1

        valid_dishes.append(record.model_dump())

    if strict and (report.restaurants.failed > 0 or report.dishes.failed > 0):
        raise ValueError(
            f"Strict import aborted: {report.restaurants.failed} restaurant errors, "
            f"{report.dishes.failed} dish errors."
        )

    if valid_restaurants:
        r_ins, r_upd, r_unch = _batch_upsert_restaurants(session, valid_restaurants)
        report.restaurants.inserted = r_ins
        report.restaurants.updated = r_upd
        report.restaurants.unchanged = r_unch

    if valid_dishes:
        d_ins, d_upd, d_unch = _batch_upsert_dishes(session, valid_dishes)
        report.dishes.inserted = d_ins
        report.dishes.updated = d_upd
        report.dishes.unchanged = d_unch

    session.flush()
    report.db_verification = verify_catalog_counts(session)

    if commit:
        session.commit()

    report.execution_time_seconds = round(time.perf_counter() - started, 3)
    return report
