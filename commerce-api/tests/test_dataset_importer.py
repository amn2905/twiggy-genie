"""Dataset importer tests: full seed, idempotency, duplicates, CSV, and missing metadata."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.services.dataset_importer import import_dataset
from tests.conftest import OFFICIAL_DATASET_PATH


def test_official_dataset_import_and_idempotency(db_session: Session) -> None:
    # First import (auto prefers JSON and skips equivalent CSV).
    report_1 = import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="auto")
    assert report_1.selected_format == "json"
    assert report_1.skipped_equivalent_format == "csv"
    assert report_1.restaurants.discovered == 120
    assert report_1.restaurants.inserted == 120
    assert report_1.restaurants.updated == 0
    assert report_1.restaurants.failed == 0
    assert report_1.dishes.discovered == 3000
    assert report_1.dishes.inserted == 3000
    assert report_1.dishes.updated == 0
    assert report_1.dishes.failed == 0
    assert report_1.db_verification["restaurants_total"] == 120
    assert report_1.db_verification["restaurants_closed"] == 9
    assert report_1.db_verification["dishes_total"] == 3000
    assert report_1.db_verification["dishes_per_restaurant_min"] == 25
    assert report_1.db_verification["dishes_per_restaurant_max"] == 25

    # Second import must be strictly idempotent with zero duplicates/updates.
    report_2 = import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="auto")
    assert report_2.restaurants.inserted == 0
    assert report_2.restaurants.updated == 0
    assert report_2.restaurants.unchanged == 120
    assert report_2.dishes.inserted == 0
    assert report_2.dishes.updated == 0
    assert report_2.dishes.unchanged == 3000
    assert db_session.execute(select(func.count(Restaurant.id))).scalar_one() == 120
    assert db_session.execute(select(func.count(Dish.id))).scalar_one() == 3000


def test_csv_import_matches_official_counts(db_session: Session) -> None:
    report = import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="csv")
    assert report.selected_format == "csv"
    assert report.skipped_equivalent_format == "json"
    assert report.restaurants.inserted == 120
    assert report.dishes.inserted == 3000
    assert report.restaurants.failed == 0
    assert report.dishes.failed == 0


def test_duplicate_detection_missing_metadata_and_validation(
    db_session: Session, tmp_path: Path
) -> None:
    restaurants = [
        {
            "id": "R801",
            "name": "Alpha Cafe",
            "city": "Bengaluru",
            "cuisine": "Healthy",
            "description": None,  # missing optional description
            "lat": 12.97,
            "lng": 77.59,
            "rating": 4.5,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 2,
        },
        {
            "id": "R801",  # duplicate ID in source
            "name": "Alpha Cafe Duplicate",
            "city": "Bengaluru",
            "cuisine": "Healthy",
            "description": "Dup",
            "lat": 12.97,
            "lng": 77.59,
            "rating": 4.0,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 2,
        },
        {
            "id": "R802",  # invalid rating > 5
            "name": "Bad Rating",
            "city": "Pune",
            "cuisine": "Street Food",
            "description": "Invalid",
            "lat": 18.5,
            "lng": 73.8,
            "rating": 7.5,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 1,
        },
    ]
    dishes = [
        {
            "id": "D8001",
            "restaurant_id": "R801",
            "name": "Mystery Bowl",
            "veg_type": None,       # missing dietary metadata
            "jain_friendly": None,  # missing jain metadata
            "spice_level": None,    # missing spice metadata
            "allergens": None,      # missing allergen metadata (must stay NULL!)
            "price": 220,
            "prep_minutes": 15,
            "rating": 4.2,
        },
        {
            "id": "D8001",  # duplicate dish ID
            "restaurant_id": "R801",
            "name": "Mystery Bowl Dup",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 1,
            "allergens": [],
            "price": 220,
            "prep_minutes": 15,
            "rating": 4.0,
        },
        {
            "id": "D8002",  # orphan restaurant_id
            "restaurant_id": "R999",
            "name": "Orphan Dish",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 1,
            "allergens": [],
            "price": 150,
            "prep_minutes": 10,
            "rating": 4.0,
        },
        {
            "id": "D8003",  # jain_friendly true on nonveg
            "restaurant_id": "R801",
            "name": "Invalid Jain",
            "veg_type": "nonveg",
            "jain_friendly": True,
            "spice_level": 2,
            "allergens": [],
            "price": 300,
            "prep_minutes": 20,
            "rating": 4.0,
        },
    ]

    (tmp_path / "restaurants.json").write_text(json.dumps(restaurants), encoding="utf-8")
    (tmp_path / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")

    report = import_dataset(db_session, tmp_path, source_format="json")

    assert report.restaurants.discovered == 3
    assert report.restaurants.inserted == 1
    assert report.restaurants.duplicate_in_source == 1
    assert report.restaurants.failed == 1

    assert report.dishes.discovered == 4
    assert report.dishes.inserted == 1
    assert report.dishes.duplicate_in_source == 1
    assert report.dishes.failed == 2

    assert report.missing_metadata["restaurant_description_missing"] == 1
    assert report.missing_metadata["dish_veg_type_missing"] == 1
    assert report.missing_metadata["dish_jain_friendly_missing"] == 1
    assert report.missing_metadata["dish_spice_level_missing"] == 1
    assert report.missing_metadata["dish_allergens_missing"] == 1
    assert report.db_verification["dishes_with_unknown_allergens"] == 1
    assert report.db_verification["dishes_with_unknown_veg_type"] == 1

    stored_dish = db_session.get(Dish, "D8001")
    assert stored_dish is not None
    assert stored_dish.allergens is None
    assert stored_dish.veg_type is None
    assert stored_dish.jain_friendly is None
    assert stored_dish.spice_level is None
