"""Comprehensive tests for group ordering, invite security, weather adapter, and suggestions."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from decimal import Decimal

import httpx
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.logging import scrub_text
from app.models.cart import Cart
from app.models.catalog import Dish, Restaurant
from app.models.group import GroupOrderInvite, GroupOrderMember
from app.services.suggestions_service import (
    build_contextual_suggestions,
    determine_meal_period,
    resolve_city_local_time,
)
from app.services.weather_service import clear_weather_cache, get_city_weather


def _seed_group_catalog(db_session) -> None:
    db_session.add_all(
        [
            Restaurant(
                id="R001",
                name="Chaat Hub 1",
                city="Bengaluru",
                cuisine="South Indian",
                description="Clean open restaurant",
                lat=12.97,
                lng=77.59,
                rating=Decimal("4.6"),
                open_hours="08:00-23:00",
                is_open=True,
                price_band=2,
            ),
            Restaurant(
                id="R002",
                name="North Spice 2",
                city="Bengaluru",
                cuisine="North Indian",
                description="Another open restaurant",
                lat=12.96,
                lng=77.58,
                rating=Decimal("4.4"),
                open_hours="11:00-23:00",
                is_open=True,
                price_band=2,
            ),
            Restaurant(
                id="R013",
                name="Closed Corner",
                city="Bengaluru",
                cuisine="Street Food",
                description="Currently closed",
                lat=12.95,
                lng=77.57,
                rating=Decimal("4.1"),
                open_hours="11:00-22:00",
                is_open=False,
                price_band=1,
            ),
        ]
    )
    db_session.flush()
    db_session.add_all(
        [
            Dish(id="D0001", restaurant_id="R001", name="Mysore Masala Dosa", veg_type="veg", jain_friendly=False, spice_level=2, allergens=[], price=343, prep_minutes=15, rating=Decimal("4.7"), is_available=True),
            Dish(id="D0010", restaurant_id="R001", name="Peanut Chaat", veg_type="veg", jain_friendly=False, spice_level=3, allergens=["peanut"], price=180, prep_minutes=10, rating=Decimal("4.3"), is_available=True),
            Dish(id="D0011", restaurant_id="R001", name="Hot Veg Soup", veg_type="veg", jain_friendly=True, spice_level=2, allergens=[], price=190, prep_minutes=12, rating=Decimal("4.5"), is_available=True),
            Dish(id="D0012", restaurant_id="R001", name="Chicken Curry", veg_type="nonveg", jain_friendly=False, spice_level=3, allergens=[], price=320, prep_minutes=20, rating=Decimal("4.6"), is_available=True),
            Dish(id="D0026", restaurant_id="R002", name="Paneer Tikka", veg_type="veg", jain_friendly=False, spice_level=3, allergens=["dairy"], price=250, prep_minutes=18, rating=Decimal("4.5"), is_available=True),
            Dish(id="D0301", restaurant_id="R013", name="Closed Samosa", veg_type="veg", jain_friendly=False, spice_level=2, allergens=[], price=100, prep_minutes=10, rating=Decimal("4.0"), is_available=True),
        ]
    )
    db_session.commit()


def _register_user(client, *, name: str, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int | None = 500, lang: str = "auto") -> tuple[str, dict]:
    email = f"grp-{uuid.uuid4().hex[:10]}@example.com"
    res = client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "StrongPassword!123",
            "city": city,
            "delivery_address": f"10 MG Road, {city}",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
            "preferred_language": lang,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["access_token"], body["user"]


def test_preferred_language_persistence_and_secret_scrubbing(api_client) -> None:
    tok, user = _register_user(api_client, name="Lang User", lang="hinglish")
    assert user["profile"]["preferred_language"] == "hinglish"

    patched = api_client.patch(
        "/api/profile",
        headers={"Authorization": f"Bearer {tok}"},
        json={"preferred_language": "hi"},
    )
    assert patched.status_code == 200
    assert patched.json()["profile"]["preferred_language"] == "hi"

    assert scrub_text("invite=tg_inv_SECRETTOKEN123456") == "invite=[REDACTED]"
    assert scrub_text("member=tg_grp_SECRETTOKEN123456") == "member=[REDACTED]"


def test_group_order_full_lifecycle_security_and_independent_guardrails(api_client, db_session) -> None:
    _seed_group_catalog(db_session)
    client = api_client
    host_tok, _ = _register_user(client, name="Host Veg", diet="veg", allergens=[], budget=400)
    jain_tok, _ = _register_user(client, name="Member Jain", diet="jain", allergens=[], budget=600)
    outsider_tok, _ = _register_user(client, name="Outsider", diet="nonveg", allergens=[])

    # Closed restaurant R013 rejected.
    closed = client.post(
        "/api/groups",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"restaurant_id": "R013", "title": "Closed Attempt"},
    )
    assert closed.status_code == 409

    # Create valid group on open restaurant R001.
    created = client.post(
        "/api/groups",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={
            "restaurant_id": "R001",
            "title": "Team Dosa Party",
            "group_budget_limit": 1500,
            "participant_limit": 3,
            "ordering_deadline_minutes": 30,
            "invite_expires_minutes": 60,
            "invite_usage_limit": 2,
        },
    )
    assert created.status_code == 201, created.text
    c_body = created.json()
    pub_id = c_body["group"]["public_id"]
    raw_invite = c_body["invite_token"]
    inv_id = c_body["invite"]["id"]
    assert raw_invite.startswith("tg_inv_")

    # Raw invite token must NEVER be stored in DB.
    stored_inv = db_session.execute(
        select(GroupOrderInvite).where(GroupOrderInvite.id == uuid.UUID(inv_id))
    ).scalar_one()
    assert stored_inv.invite_token_hash != raw_invite
    assert len(stored_inv.invite_token_hash) == 64

    # Preview via POST body (keeps token out of query string).
    prev_inv = client.post(f"/api/groups/{pub_id}/invite-preview", json={"invite_token": raw_invite})
    assert prev_inv.status_code == 200
    assert prev_inv.json()["restaurant"]["id"] == "R001"

    # Outsider without invite/membership cannot read group.
    assert client.get(f"/api/groups/{pub_id}", headers={"Authorization": f"Bearer {outsider_tok}"}).status_code == 403
    client.cookies.clear()
    assert client.get(f"/api/groups/{pub_id}").status_code == 401

    # Member joins authenticated (Jain).
    j_auth = client.post(
        f"/api/groups/{pub_id}/join",
        headers={"Authorization": f"Bearer {jain_tok}"},
        json={"invite_token": raw_invite, "display_name": "Jain Friend"},
    )
    assert j_auth.status_code == 201, j_auth.text
    jain_mem_id = j_auth.json()["member_id"]

    # Guest joins with peanut allergy (usage_count reaches limit 2/2).
    j_guest = client.post(
        f"/api/groups/{pub_id}/join",
        json={"invite_token": raw_invite, "display_name": "Allergic Guest", "diet": "veg", "allergens": ["peanut"]},
    )
    assert j_guest.status_code == 201, j_guest.text
    guest_tok = j_guest.json()["member_token"]
    assert guest_tok.startswith("tg_grp_")

    # Raw guest token must NOT be stored in DB.
    stored_mem = db_session.execute(
        select(GroupOrderMember).where(GroupOrderMember.id == uuid.UUID(j_guest.json()["member_id"]))
    ).scalar_one()
    assert stored_mem.access_token_hash != guest_tok

    # Invite usage limit (2) now blocks a 3rd join.
    assert (
        client.post(
            f"/api/groups/{pub_id}/join",
            json={"invite_token": raw_invite, "display_name": "Extra Guest", "diet": "veg"},
        ).status_code
        == 409
    )

    # Rotate & revoke invite check.
    rot = client.post(
        f"/api/groups/{pub_id}/invite",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"expires_minutes": 30, "usage_limit": 5},
    )
    assert rot.status_code == 201
    rot_tok = rot.json()["invite_token"]
    rot_id = rot.json()["invite"]["id"]
    assert client.delete(f"/api/groups/{pub_id}/invite/{rot_id}", headers={"Authorization": f"Bearer {host_tok}"}).status_code == 200
    assert client.post(f"/api/groups/{pub_id}/join", json={"invite_token": rot_tok, "display_name": "Revoked"}).status_code == 403

    # Independent member dietary/allergen guardrails!
    # Host (veg) adds safe veg D0001 (qty 6 -> ₹2,058 subtotal, ₹2,093 total > ₹2,000 AND > ₹400 host budget!).
    h_add = client.post(
        f"/api/groups/{pub_id}/items",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"dish_id": "D0001", "quantity": 6},
    )
    assert h_add.status_code == 201, h_add.text
    host_item_id = h_add.json()["members"][0]["items"][0]["id"]

    # Host cannot add dish from another restaurant R002.
    other_rest_dish = db_session.execute(text("SELECT id FROM dishes WHERE restaurant_id = 'R002' AND veg_type='veg' LIMIT 1")).scalar_one()
    assert (
        client.post(
            f"/api/groups/{pub_id}/items",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"dish_id": other_rest_dish, "quantity": 1},
        ).status_code
        == 409
    )

    # Jain member cannot add non-Jain dish D0001.
    assert (
        client.post(
            f"/api/groups/{pub_id}/items",
            headers={"Authorization": f"Bearer {jain_tok}"},
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 409
    )

    # Peanut-allergic guest cannot add peanut dish D0010, and can add safe veg D0001.
    peanut_dish = db_session.execute(
        text("SELECT id FROM dishes WHERE restaurant_id = 'R001' AND veg_type='veg' AND allergens @> '[\"peanut\"]'::jsonb LIMIT 1")
    ).scalar()
    if peanut_dish:
        assert (
            client.post(
                f"/api/groups/{pub_id}/items",
                headers={"X-Group-Member-Token": guest_tok},
                json={"dish_id": peanut_dish, "quantity": 1},
            ).status_code
            == 409
        )

    # Guest adds safe veg D0001.
    g_add = client.post(
        f"/api/groups/{pub_id}/items",
        headers={"X-Group-Member-Token": guest_tok},
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert g_add.status_code == 201, g_add.text

    # Member ownership: guest CANNOT modify or delete host's item, and CANNOT lock/cancel/preview/confirm!
    assert (
        client.patch(
            f"/api/groups/{pub_id}/items/{host_item_id}",
            headers={"X-Group-Member-Token": guest_tok},
            json={"quantity": 1},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/groups/{pub_id}/items/{host_item_id}",
            headers={"X-Group-Member-Token": guest_tok},
        ).status_code
        == 403
    )
    assert client.post(f"/api/groups/{pub_id}/lock", headers={"X-Group-Member-Token": guest_tok}).status_code in {401, 403}
    assert client.post(f"/api/groups/{pub_id}/checkout/preview", headers={"Authorization": f"Bearer {jain_tok}"}).status_code == 403

    # Unknown (NULL) allergen metadata conservatively rejected for peanut-allergic guest.
    orig_alg = db_session.execute(text("SELECT allergens FROM dishes WHERE id = 'D0001'")).scalar()
    try:
        db_session.execute(text("UPDATE dishes SET allergens = NULL WHERE id = 'D0001'"))
        db_session.commit()
        null_res = client.post(
            f"/api/groups/{pub_id}/items",
            headers={"X-Group-Member-Token": guest_tok},
            json={"dish_id": "D0001", "quantity": 1},
        )
        assert null_res.status_code == 409
        assert null_res.json()["error"]["code"] == "ALLERGEN_DATA_UNKNOWN"
    finally:
        db_session.execute(
            text("UPDATE dishes SET allergens = CAST(:a AS jsonb) WHERE id = 'D0001'"),
            {"a": json.dumps(orig_alg)},
        )
        db_session.commit()

    # Host removes Jain member cleanly while OPEN.
    assert client.delete(f"/api/groups/{pub_id}/members/{jain_mem_id}", headers={"Authorization": f"Bearer {host_tok}"}).status_code == 200

    # Lock group -> guest can no longer add items.
    assert client.post(f"/api/groups/{pub_id}/lock", headers={"Authorization": f"Bearer {host_tok}"}).status_code == 200
    assert (
        client.post(
            f"/api/groups/{pub_id}/items",
            headers={"X-Group-Member-Token": guest_tok},
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 409
    )

    # Preview -> requires BOTH budget override AND high-value (> ₹2,000) approval!
    prev = client.post(f"/api/groups/{pub_id}/checkout/preview", headers={"Authorization": f"Bearer {host_tok}"})
    assert prev.status_code == 200, prev.text
    pbody = prev.json()
    conf_id = pbody["confirmation_id"]
    assert pbody["requires_budget_override"] is True
    assert pbody["requires_high_value_confirm"] is True
    assert pbody["final_total"] == 2436

    # Confirm before approvals -> blocked.
    assert (
        client.post(
            f"/api/groups/{pub_id}/checkout/confirm",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"confirmation_id": conf_id},
        ).status_code
        == 409
    )

    # Approve budget only -> high-value still blocks!
    assert (
        client.post(
            f"/api/groups/{pub_id}/checkout/approve-budget-override",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"confirmation_id": conf_id},
        ).status_code
        == 200
    )
    hv_blk = client.post(
        f"/api/groups/{pub_id}/checkout/confirm",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"confirmation_id": conf_id},
    )
    assert hv_blk.status_code == 409
    assert hv_blk.json()["error"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Approve high-value -> consolidated order succeeds!
    assert (
        client.post(
            f"/api/groups/{pub_id}/checkout/approve-high-value",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"confirmation_id": conf_id},
        ).status_code
        == 200
    )
    placed = client.post(
        f"/api/groups/{pub_id}/checkout/confirm",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"confirmation_id": conf_id},
    )
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["total_amount"] == 2436
    assert order["budget_override_used"] is True
    assert order["high_value_confirmed"] is True
    assert len(order["items"]) == 2

    # Duplicate confirmation rejected.
    dup = client.post(
        f"/api/groups/{pub_id}/checkout/confirm",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"confirmation_id": conf_id},
    )
    assert dup.status_code == 409


def test_weather_adapter_cache_stale_failure_and_suggestions_safety(api_client, db_session) -> None:
    _seed_group_catalog(db_session)
    client = api_client
    clear_weather_cache()
    settings = get_settings()

    # Unknown city -> unavailable (never fabricates coordinates).
    unk = get_city_weather("Atlantis", settings)
    assert unk.available is False and unk.source == "unavailable"

    # Live Open-Meteo fetch + cache hit.
    calls = 0

    def ok_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": "2026-12-24T08:00",
                    "temperature_2m": 22.5,
                    "precipitation": 2.4,
                    "weather_code": 61,
                    "cloud_cover": 90,
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(ok_handler)) as hc:
        w1 = get_city_weather("Bengaluru", settings, http_client=hc)
        w2 = get_city_weather("Bengaluru", settings, http_client=hc)
    assert w1.available is True and w1.condition == "rain" and w1.source == "open_meteo_live"
    assert w2.source == "open_meteo_cache" and w2.is_stale is False
    assert calls == 1

    # Expired TTL + failing provider -> honest stale_cache (never labeled live!).
    short_settings = settings.model_copy(update={"weather_cache_ttl_seconds": 0})
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503))) as hc_fail:
        w_stale = get_city_weather("Bengaluru", short_settings, http_client=hc_fail)
    assert w_stale.source == "stale_cache" and w_stale.is_stale is True

    # Meal periods in Asia/Kolkata.
    for hour, expected in ((8, "breakfast"), (13, "lunch"), (17, "evening_snacks"), (21, "dinner"), (1, "late_night")):
        dt_utc = datetime(2026, 12, 24, hour, 0, tzinfo=timezone.utc).replace(tzinfo=None)
        local_dt = datetime(2026, 12, 24, hour, 0, tzinfo=resolve_city_local_time("Bengaluru")[0].tzinfo)
        assert determine_meal_period(local_dt) == expected
        _ = dt_utc

    # Suggestions enforce diet, allergens, closed restaurants, and never touch carts!
    tok, user = _register_user(client, name="Suggest User", diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)
    from app.models.user import User
    u_orm = db_session.get(User, uuid.UUID(user["id"]))
    assert u_orm is not None and u_orm.profile is not None
    res = build_contextual_suggestions(
        db_session,
        u_orm.profile,
        settings,
        limit=8,
        weather_override=w1,
    )
    assert res["dishes"]
    for d in res["dishes"]:
        assert d["veg_type"] == "veg"
        assert d["allergens"] is not None and "peanut" not in d["allergens"]
        assert d["price_inr"] <= 400
    assert db_session.execute(select(Cart).where(Cart.user_id == u_orm.id)).scalar_one_or_none() is None

    # HTTP route check (returns valid structure even when weather is offline).
    clear_weather_cache()
    api_s = client.get("/api/suggestions?limit=4", headers={"Authorization": f"Bearer {tok}"})
    assert api_s.status_code == 200
    assert "meal_period" in api_s.json()
    _ = timedelta
