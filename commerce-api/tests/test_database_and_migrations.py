"""PostgreSQL connectivity, Alembic migration, and relationship integrity tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, sha256_hex
from app.database.session import check_database_health
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
    UserProfile,
)

EXPECTED_TABLES = {
    "users",
    "user_profiles",
    "mcp_tokens",
    "revoked_tokens",
    "restaurants",
    "dishes",
    "carts",
    "cart_items",
    "order_confirmations",
    "orders",
    "order_items",
    "order_status_history",
}


def test_database_connection_and_expected_tables(migrated_engine, db_session: Session) -> None:
    info = check_database_health(db_session)
    assert info["connected"] is True
    assert "test" in str(info["database_name"]).lower()

    tables = set(inspect(migrated_engine).get_table_names())
    assert EXPECTED_TABLES.issubset(tables)


def test_migrations_downgrade_and_upgrade_cleanly(migrated_engine, alembic_config) -> None:
    command.downgrade(alembic_config, "base")
    tables_after_down = set(inspect(migrated_engine).get_table_names())
    assert EXPECTED_TABLES.isdisjoint(tables_after_down)

    command.upgrade(alembic_config, "head")
    tables_after_up = set(inspect(migrated_engine).get_table_names())
    assert EXPECTED_TABLES.issubset(tables_after_up)


def test_user_profile_diet_and_allergen_constraints(db_session: Session) -> None:
    user = User(
        name="Test User",
        email="dietcheck@example.com",
        password_hash=hash_password("ValidPass!23"),
    )
    db_session.add(user)
    db_session.flush()

    profile = UserProfile(
        user_id=user.id,
        diet="eggetarian",
        allergens=["peanut", "dairy"],
        default_budget=500,
        city="Bengaluru",
    )
    db_session.add(profile)
    db_session.commit()

    # Invalid diet must be rejected by CHECK constraint.
    bad_user = User(
        name="Bad Diet",
        email="baddiet@example.com",
        password_hash=hash_password("ValidPass!23"),
    )
    db_session.add(bad_user)
    db_session.flush()
    db_session.add(UserProfile(user_id=bad_user.id, diet="invalid_diet"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_relationship_integrity_and_duplicate_dish_names_allowed(db_session: Session) -> None:
    rest = Restaurant(
        id="R900",
        name="Integrity Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Test restaurant",
        lat=12.97,
        lng=77.59,
        rating=Decimal("4.2"),
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    # Duplicate dish names within the same restaurant must be allowed.
    d1 = Dish(
        id="D9001",
        restaurant_id="R900",
        name="Rava Upma",
        veg_type="veg",
        jain_friendly=True,
        spice_level=0,
        allergens=[],
        price=150,
        prep_minutes=12,
        rating=Decimal("4.1"),
    )
    d2 = Dish(
        id="D9002",
        restaurant_id="R900",
        name="Rava Upma",
        veg_type="veg",
        jain_friendly=True,
        spice_level=1,
        allergens=None,  # Unknown allergen metadata allowed and preserved as NULL.
        price=180,
        prep_minutes=15,
        rating=Decimal("4.4"),
    )
    user = User(
        name="Order Owner",
        email="owner@example.com",
        password_hash=hash_password("Secret!12345"),
    )
    db_session.add_all([rest, d1, d2, user])
    db_session.flush()

    cart = Cart(user_id=user.id, restaurant_id="R900", status="active")
    db_session.add(cart)
    db_session.flush()

    item = CartItem(cart_id=cart.id, dish_id="D9001", quantity=2, unit_price=150)
    db_session.add(item)

    now = datetime.now(timezone.utc)
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        restaurant_id="R900",
        confirmation_id_hash=sha256_hex("raw-secret-never-stored"),
        cart_fingerprint=sha256_hex("cart-fingerprint"),
        cart_snapshot={"items": [{"dish_id": "D9001", "quantity": 2}]},
        subtotal=300,
        delivery_fee=35,
        service_fee=0,
        quoted_total=335,
        eta_minutes=25,
        delivery_address="12 MG Road",
        expires_at=now + timedelta(minutes=15),
    )
    db_session.add(confirmation)
    db_session.flush()

    order = Order(
        user_id=user.id,
        restaurant_id="R900",
        confirmation_id_ref=confirmation.id,
        order_number=f"TWG-{uuid.uuid4().hex[:8].upper()}",
        status="PLACED",
        subtotal=300,
        delivery_fee=35,
        service_fee=0,
        total_amount=335,
        delivery_address="12 MG Road",
        eta_minutes=25,
    )
    db_session.add(order)
    db_session.flush()

    db_session.add(
        OrderItem(
            order_id=order.id,
            dish_id="D9001",
            dish_name_snapshot="Rava Upma",
            veg_type_snapshot="veg",
            jain_friendly_snapshot=True,
            allergens_snapshot=[],
            quantity=2,
            unit_price=150,
            total_price=300,
        )
    )
    db_session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status="PLACED",
            actor="system",
            description="Order placed.",
        )
    )
    db_session.commit()

    # Only one active cart per user is permitted.
    second_active_cart = Cart(user_id=user.id, restaurant_id="R900", status="active")
    db_session.add(second_active_cart)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Unknown allergen metadata must remain SQL NULL (never coerced to []).
    persisted_null = db_session.execute(
        text("SELECT allergens IS NULL FROM dishes WHERE id = 'D9002'")
    ).scalar_one()
    assert persisted_null is True

    # Non-veg dish marked jain_friendly must fail DB CHECK constraint.
    bad_dish = Dish(
        id="D9999",
        restaurant_id="R900",
        name="Invalid Jain Chicken",
        veg_type="nonveg",
        jain_friendly=True,
        spice_level=3,
        allergens=[],
        price=200,
        prep_minutes=15,
        rating=Decimal("4.0"),
    )
    db_session.add(bad_dish)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_order_confirmation_approval_check_constraint(db_session: Session) -> None:
    rest = Restaurant(
        id="R901",
        name="Check Cafe",
        city="Pune",
        cuisine="Healthy",
        description=None,
        lat=18.5,
        lng=73.8,
        rating=Decimal("4.0"),
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    user = User(
        name="Approver",
        email="approver@example.com",
        password_hash=hash_password("Secret!12345"),
    )
    db_session.add_all([rest, user])
    db_session.flush()

    bad_confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=None,
        restaurant_id="R901",
        confirmation_id_hash=sha256_hex("secret-2"),
        cart_fingerprint=sha256_hex("fp-2"),
        cart_snapshot={"items": []},
        subtotal=2500,
        delivery_fee=35,
        service_fee=0,
        quoted_total=2535,
        requires_high_value_confirm=True,
        high_value_approved=True,
        high_value_approved_at=None,  # Violates approval binding CHECK!
        high_value_approved_total=None,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db_session.add(bad_confirmation)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
