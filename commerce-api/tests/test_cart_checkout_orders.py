"""Phase 2 tests: cart, checkout security, dual approvals, concurrency, orders, and simulator."""

from __future__ import annotations

import concurrent.futures
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.security import sha256_hex
from app.models.catalog import Dish, Restaurant
from app.models.order import Order, OrderConfirmation, OrderStatusHistory
from app.services.checkout_service import place_order
from app.services.auth_service import get_user_with_profile
from app.services.order_simulator import advance_due_orders


def _seed_catalog(db: Session) -> None:
    r1 = Restaurant(
        id="R100",
        name="Safe Spice Open",
        city="Bengaluru",
        cuisine="South Indian",
        description="Clean test restaurant",
        lat=12.97,
        lng=77.59,
        rating=Decimal("4.6"),
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    r2 = Restaurant(
        id="R200",
        name="Second Open Rest",
        city="Bengaluru",
        cuisine="North Indian",
        description="Another restaurant",
        lat=12.98,
        lng=77.60,
        rating=Decimal("4.2"),
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    r_closed = Restaurant(
        id="R300",
        name="Closed Kitchen",
        city="Bengaluru",
        cuisine="Healthy",
        description="Closed for testing",
        lat=12.97,
        lng=77.59,
        rating=Decimal("4.0"),
        open_hours="10:00-23:00",
        is_open=False,
        price_band=1,
    )
    dishes = [
        Dish(
            id="D1001",
            restaurant_id="R100",
            name="Veg Safe Dosa",
            veg_type="veg",
            jain_friendly=True,
            spice_level=3,
            allergens=[],
            price=200,
            prep_minutes=12,
            rating=Decimal("4.5"),
            is_available=True,
        ),
        Dish(
            id="D1002",
            restaurant_id="R100",
            name="Peanut Chutney Bowl",
            veg_type="veg",
            jain_friendly=False,
            spice_level=2,
            allergens=["peanut"],
            price=180,
            prep_minutes=10,
            rating=Decimal("4.0"),
            is_available=True,
        ),
        Dish(
            id="D1003",
            restaurant_id="R100",
            name="Chicken Curry",
            veg_type="nonveg",
            jain_friendly=False,
            spice_level=4,
            allergens=[],
            price=350,
            prep_minutes=20,
            rating=Decimal("4.4"),
            is_available=True,
        ),
        Dish(
            id="D1004",
            restaurant_id="R100",
            name="Sold Out Special",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=190,
            prep_minutes=10,
            rating=Decimal("4.1"),
            is_available=False,
        ),
        Dish(
            id="D2001",
            restaurant_id="R200",
            name="Other Rest Paneer",
            veg_type="veg",
            jain_friendly=False,
            spice_level=2,
            allergens=["dairy"],
            price=250,
            prep_minutes=15,
            rating=Decimal("4.3"),
            is_available=True,
        ),
        Dish(
            id="D3001",
            restaurant_id="R300",
            name="Closed Salad",
            veg_type="veg",
            jain_friendly=True,
            spice_level=0,
            allergens=[],
            price=150,
            prep_minutes=10,
            rating=Decimal("4.0"),
            is_available=True,
        ),
    ]
    db.add_all([r1, r2, r_closed, *dishes])
    db.commit()


def _auth_headers(client: TestClient, email: str, *, diet: str = "veg", allergens=None, budget: int | None = 500) -> tuple[dict, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "name": "Test Buyer",
            "email": email,
            "password": "StrongPassword!123",
            "city": "Bengaluru",
            "delivery_address": "100 Indiranagar, Bengaluru",
            "diet": diet,
            "allergens": allergens if allergens is not None else ["peanut"],
            "default_budget": budget,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def test_cart_crud_isolation_and_guardrail_rejections(
    api_client: TestClient, db_session: Session
) -> None:
    _seed_catalog(db_session)
    h1, _ = _auth_headers(api_client, "cart1@example.com")
    h2, _ = _auth_headers(api_client, "cart2@example.com")

    # Add valid veg/peanut-free dish.
    added = api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    assert added.status_code == 201
    cart = added.json()
    assert cart["pricing"]["subtotal"] == 200
    assert cart["pricing"]["delivery_fee"] == 35
    assert cart["pricing"]["service_fee"] == 0
    assert cart["pricing"]["total_amount"] == 235
    item_id = cart["items"][0]["id"]

    # Update quantity.
    upd = api_client.patch(f"/api/cart/items/{item_id}", headers=h1, json={"quantity": 2})
    assert upd.status_code == 200
    assert upd.json()["pricing"]["subtotal"] == 400
    assert upd.json()["pricing"]["total_amount"] == 435

    # Cross-user cart item modification rejected (404).
    assert api_client.patch(f"/api/cart/items/{item_id}", headers=h2, json={"quantity": 1}).status_code == 404
    assert api_client.delete(f"/api/cart/items/{item_id}", headers=h2).status_code == 404

    # Mixed-restaurant cart rejected.
    mixed = api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D2001", "quantity": 1})
    assert mixed.status_code == 409
    assert mixed.json()["error"]["code"] == "CART_RESTAURANT_CONFLICT"

    # Allergen, diet, unavailable dish, and closed restaurant rejected.
    assert api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1002", "quantity": 1}).json()["error"]["code"] == "ALLERGEN_VIOLATION"
    assert api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1003", "quantity": 1}).json()["error"]["code"] == "DIETARY_VIOLATION"
    assert api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1004", "quantity": 1}).json()["error"]["code"] == "DISH_UNAVAILABLE"
    assert api_client.post("/api/cart/items", headers=h2, json={"dish_id": "D3001", "quantity": 1}).json()["error"]["code"] == "RESTAURANT_CLOSED"

    # Remove item & clear cart.
    removed = api_client.delete(f"/api/cart/items/{item_id}", headers=h1)
    assert removed.status_code == 200
    assert removed.json()["items"] == []

    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    cleared = api_client.delete("/api/cart", headers=h1)
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []


def test_checkout_dual_independent_approvals_and_spoofed_flags(
    api_client: TestClient, db_session: Session
) -> None:
    _seed_catalog(db_session)
    h1, _ = _auth_headers(api_client, "both@example.com", diet="veg", allergens=[], budget=400)

    # 11 * 200 = 2200 + 35 = 2235 -> exceeds saved budget (400) AND > ₹2,000!
    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 11})
    preview_res = api_client.post("/api/checkout/preview", headers=h1)
    assert preview_res.status_code == 201
    preview = preview_res.json()
    conf_id = preview["confirmation_id"]
    assert preview["final_total"] == 2235
    assert preview["requires_budget_override"] is True
    assert preview["budget_excess_inr"] == 1835
    assert preview["requires_high_value_confirm"] is True
    assert preview["budget_override_approved"] is False
    assert preview["high_value_approved"] is False

    # Raw confirmation secret must NEVER be stored in DB.
    raw_row = db_session.execute(
        select(OrderConfirmation).where(OrderConfirmation.confirmation_id_hash == conf_id)
    ).scalar_one_or_none()
    assert raw_row is None
    hashed_row = db_session.execute(
        select(OrderConfirmation).where(OrderConfirmation.confirmation_id_hash == sha256_hex(conf_id))
    ).scalar_one()
    assert hashed_row.status == "pending"

    # Spoofed client/LLM approval flags MUST NOT bypass backend checks.
    spoof = api_client.post(
        "/api/checkout/place-order",
        headers=h1,
        json={
            "confirmation_id": conf_id,
            "budget_override_approved": True,
            "high_value_approved": True,
            "override_budget": True,
        },
    )
    assert spoof.status_code == 409
    assert spoof.json()["error"]["code"] == "BUDGET_OVERRIDE_REQUIRED"

    # Approve ONLY budget override -> still blocked waiting for high-value confirmation.
    b_app = api_client.post(
        f"/api/checkout/confirmations/{conf_id}/approve-budget-override", headers=h1
    )
    assert b_app.status_code == 200
    assert b_app.json()["ready_to_place"] is False

    still_blocked = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_id})
    assert still_blocked.status_code == 409
    assert still_blocked.json()["error"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Approve independent high-value confirmation -> now ready!
    hv_app = api_client.post(
        f"/api/checkout/confirmations/{conf_id}/approve-high-value", headers=h1
    )
    assert hv_app.status_code == 200
    assert hv_app.json()["ready_to_place"] is True

    placed = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_id})
    assert placed.status_code == 201
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 2235
    assert order["budget_override_used"] is True
    assert order["high_value_confirmed"] is True
    assert order["items"][0]["dish_name_snapshot"] == "Veg Safe Dosa"
    assert order["status_history"][0]["new_status"] == "PLACED"

    # Saved default budget must NOT have been permanently changed.
    assert api_client.get("/api/profile", headers=h1).json()["profile"]["default_budget"] == 400

    # Reusing the consumed confirmation MUST fail.
    reuse = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_id})
    assert reuse.status_code == 409
    assert reuse.json()["error"]["code"] == "CONFIRMATION_ALREADY_USED"


def test_checkout_security_invalid_expired_cross_user_modified_price_and_closed(
    api_client: TestClient, db_session: Session
) -> None:
    _seed_catalog(db_session)
    h1, _ = _auth_headers(api_client, "sec1@example.com", budget=1000)
    h2, _ = _auth_headers(api_client, "sec2@example.com", budget=1000)

    # Missing/invalid confirmation.
    assert api_client.post("/api/checkout/place-order", headers=h1, json={}).status_code == 422
    assert (
        api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": "tg_conf_fake"}).status_code
        == 404
    )

    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    conf_id = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]

    # Another user cannot use or approve User 1's confirmation.
    assert api_client.post("/api/checkout/place-order", headers=h2, json={"confirmation_id": conf_id}).status_code == 404
    assert api_client.post(f"/api/checkout/confirmations/{conf_id}/approve-budget-override", headers=h2).status_code == 404

    # Expired confirmation rejected.
    row = db_session.execute(
        select(OrderConfirmation).where(OrderConfirmation.confirmation_id_hash == sha256_hex(conf_id))
    ).scalar_one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db_session.commit()
    exp_res = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_id})
    assert exp_res.status_code == 409
    assert exp_res.json()["error"]["code"] == "CONFIRMATION_EXPIRED"

    # Cart modification invalidates confirmation.
    conf_mod = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    mod_res = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_mod})
    assert mod_res.status_code == 409
    assert mod_res.json()["error"]["code"] == "CONFIRMATION_INVALIDATED"

    # Price change after preview rejected.
    conf_price = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    dish = db_session.get(Dish, "D1001")
    assert dish is not None
    dish.price = 250
    db_session.commit()
    price_res = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_price})
    assert price_res.status_code == 409
    assert price_res.json()["error"]["code"] == "CART_MODIFIED_AFTER_PREVIEW"
    dish.price = 200
    db_session.commit()

    # Restaurant closed after preview rejected.
    conf_closed = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    rest = db_session.get(Restaurant, "R100")
    assert rest is not None
    rest.is_open = False
    db_session.commit()
    closed_res = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_closed})
    assert closed_res.status_code == 409
    assert closed_res.json()["error"]["code"] == "RESTAURANT_CLOSED"
    rest.is_open = True
    db_session.commit()

    # Dish made unavailable after preview rejected.
    conf_unavail = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    dish.is_available = False
    db_session.commit()
    unavail_res = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": conf_unavail})
    assert unavail_res.status_code == 409
    assert unavail_res.json()["error"]["code"] == "DISH_UNAVAILABLE"


def test_concurrent_place_order_prevents_replay(
    api_client: TestClient, db_session: Session, migrated_engine
) -> None:
    _seed_catalog(db_session)
    h1, user_id_str = _auth_headers(api_client, "race@example.com", budget=1000)
    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    conf_id = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    db_session.commit()

    factory = sessionmaker(bind=migrated_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    settings = get_settings()
    user_id = uuid.UUID(user_id_str)

    def _attempt() -> str:
        s = factory()
        try:
            u = get_user_with_profile(s, user_id)
            order = place_order(s, u, conf_id, settings)
            return f"OK:{order.order_number}"
        except Exception as exc:
            s.rollback()
            return f"ERR:{getattr(exc, 'code', type(exc).__name__)}"
        finally:
            s.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _i: _attempt(), range(2)))

    successes = [r for r in results if r.startswith("OK:")]
    failures = [r for r in results if r.startswith("ERR:")]
    assert len(successes) == 1, results
    assert len(failures) == 1, results


def test_order_cancellation_isolation_and_simulator_lifecycle(
    api_client: TestClient, db_session: Session
) -> None:
    _seed_catalog(db_session)
    h1, _ = _auth_headers(api_client, "life1@example.com", budget=1000)
    h2, _ = _auth_headers(api_client, "life2@example.com", budget=1000)
    settings = get_settings()

    # Place Order 1 -> cancel before OUT_FOR_DELIVERY.
    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    c1 = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    o1 = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": c1}).json()
    o1_id = o1["id"]

    # Cross-user order access & cancellation blocked.
    assert api_client.get(f"/api/orders/{o1_id}", headers=h2).status_code == 404
    assert api_client.post(f"/api/orders/{o1_id}/cancel", headers=h2).status_code == 404

    cancelled = api_client.post(
        f"/api/orders/{o1_id}/cancel", headers=h1, json={"reason": "Changed my mind"}
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # Double-cancellation rejected.
    assert api_client.post(f"/api/orders/{o1_id}/cancel", headers=h1).status_code == 409

    # Simulator must NOT advance cancelled order.
    future = datetime.now(timezone.utc) + timedelta(minutes=10)
    moved_cancel = advance_due_orders(db_session, settings, now=future)
    assert moved_cancel == []

    # Place Order 2 -> advance through complete lifecycle deterministically.
    api_client.post("/api/cart/items", headers=h1, json={"dish_id": "D1001", "quantity": 1})
    c2 = api_client.post("/api/checkout/preview", headers=h1).json()["confirmation_id"]
    o2 = api_client.post("/api/checkout/place-order", headers=h1, json={"confirmation_id": c2}).json()
    o2_id = o2["id"]
    db_session.expire_all()

    base_time = datetime.fromisoformat(o2["status_updated_at"])
    expected_steps = [
        ("ACCEPTED", 15),
        ("PREPARING", 35),
        ("OUT_FOR_DELIVERY", 60),
        ("DELIVERED", 90),
    ]
    for expected_status, offset_secs in expected_steps:
        tick_time = base_time + timedelta(seconds=offset_secs + 1)
        transitions = advance_due_orders(db_session, settings, now=tick_time)
        assert len(transitions) == 1
        assert transitions[0].new_status == expected_status
        # Running again at same timestamp must NOT duplicate transition.
        assert advance_due_orders(db_session, settings, now=tick_time) == []
        # Cancellation must be rejected once OUT_FOR_DELIVERY or DELIVERED.
        if expected_status in {"OUT_FOR_DELIVERY", "DELIVERED"}:
            bad_cancel = api_client.post(f"/api/orders/{o2_id}/cancel", headers=h1)
            assert bad_cancel.status_code == 409
            assert bad_cancel.json()["error"]["code"] == "ORDER_NOT_CANCELLABLE"

    # Full history check on Order 2.
    detail = api_client.get(f"/api/orders/{o2_id}", headers=h1).json()
    assert detail["status"] == "DELIVERED"
    statuses = [h["new_status"] for h in detail["status_history"]]
    assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert len(api_client.get("/api/orders", headers=h1).json()) == 2
