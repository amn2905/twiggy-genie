"""API endpoint tests for health, restaurant browsing, menus, and error handling."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.services.dataset_importer import import_dataset
from tests.conftest import OFFICIAL_DATASET_PATH


def test_health_endpoints(api_client: TestClient) -> None:
    res = api_client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID")
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "Twiggy Commerce API"

    db_res = api_client.get("/api/health/database")
    assert db_res.status_code == 200
    db_body = db_res.json()
    assert db_body["status"] == "ok"
    assert db_body["connected"] is True
    assert "PostgreSQL" in db_body["server_version"]


def test_list_and_get_restaurants_from_postgres(
    api_client: TestClient, db_session: Session
) -> None:
    import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="json")

    res = api_client.get("/api/restaurants?city=Bengaluru&page=1&page_size=10")
    assert res.status_code == 200
    payload = res.json()
    assert payload["pagination"]["total_items"] == 20
    assert payload["pagination"]["total_pages"] == 2
    assert len(payload["items"]) == 10
    assert all(r["city"] == "Bengaluru" for r in payload["items"])

    open_res = api_client.get("/api/restaurants?is_open=false&page_size=20")
    assert open_res.status_code == 200
    assert open_res.json()["pagination"]["total_items"] == 9

    detail_res = api_client.get("/api/restaurants/R001")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["id"] == "R001"
    assert detail["dish_count"] == 25


def test_get_menu_and_conservative_unknown_allergen_filter(
    api_client: TestClient, db_session: Session
) -> None:
    import_dataset(db_session, OFFICIAL_DATASET_PATH, source_format="json")

    # Add a synthetic dish with NULL allergen metadata to verify conservative exclusion.
    unknown_dish = Dish(
        id="D9901",
        restaurant_id="R001",
        name="Unverified Chef Special",
        veg_type="veg",
        jain_friendly=False,
        spice_level=3,
        allergens=None,
        price=199,
        prep_minutes=15,
        rating=Decimal("4.3"),
    )
    db_session.add(unknown_dish)
    # Also simulate an externally written JSON literal 'null'::jsonb (not SQL NULL).
    db_session.execute(
        text(
            """
            INSERT INTO dishes (
                id, restaurant_id, name, veg_type, jain_friendly,
                spice_level, allergens, price, prep_minutes, rating
            ) VALUES (
                'D9902', 'R001', 'External Null JSONB Dish', 'veg', false,
                2, 'null'::jsonb, 210, 15, 4.1
            )
            """
        )
    )
    db_session.commit()

    # Unfiltered menu surfaces unknown metadata explicitly.
    full_menu = api_client.get("/api/restaurants/R001/menu?page_size=50")
    assert full_menu.status_code == 200
    full_items = full_menu.json()["items"]
    assert full_menu.json()["pagination"]["total_items"] == 27
    unverified = next(d for d in full_items if d["id"] == "D9901")
    assert unverified["allergens"] is None
    assert unverified["is_allergen_data_known"] is False

    # Filtering out peanuts MUST exclude D9901 (SQL NULL), D9902 ('null'::jsonb), and all peanut dishes.
    safe_menu = api_client.get("/api/restaurants/R001/menu?exclude_allergens=peanuts&page_size=50")
    assert safe_menu.status_code == 200
    safe_items = safe_menu.json()["items"]
    assert all(d["id"] not in {"D9901", "D9902"} for d in safe_items)
    assert all(d["allergens"] is not None and "peanut" not in d["allergens"] for d in safe_items)

    # Filtering spice_level=0 works (dataset contains 0).
    mild_menu = api_client.get("/api/restaurants/R001/menu?min_spice=0&max_spice=0")
    assert mild_menu.status_code == 200
    assert all(d["spice_level"] == 0 for d in mild_menu.json()["items"])


def test_invalid_and_missing_restaurant_ids(api_client: TestClient) -> None:
    missing = api_client.get("/api/restaurants/R999")
    assert missing.status_code == 404
    err = missing.json()["error"]
    assert err["code"] == "RESTAURANT_NOT_FOUND"
    assert err["request_id"]

    missing_menu = api_client.get("/api/restaurants/R999/menu")
    assert missing_menu.status_code == 404

    malformed = api_client.get("/api/restaurants/bad$id!")
    assert malformed.status_code == 422
    assert malformed.json()["error"]["code"] == "VALIDATION_ERROR"
