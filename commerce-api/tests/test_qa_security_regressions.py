"""Pre-production QA regression tests for profile/scope security, group checks, and weather safety."""

from __future__ import annotations

import math
import uuid
from decimal import Decimal

import httpx
from sqlalchemy import text

from app.core.config import get_settings
from app.models.catalog import Dish, Restaurant
from app.services.weather_service import clear_weather_cache, get_city_weather


def _seed_qa_catalog(db_session) -> None:
    if db_session.get(Restaurant, "R001") is None:
        db_session.add(
            Restaurant(
                id="R001",
                name="QA Spice Hub",
                city="Bengaluru",
                cuisine="South Indian",
                description="Open QA restaurant",
                lat=12.97,
                lng=77.59,
                rating=Decimal("4.6"),
                open_hours="08:00-23:00",
                is_open=True,
                price_band=2,
            )
        )
        db_session.flush()
    if db_session.get(Dish, "D0001") is None:
        db_session.add(
            Dish(
                id="D0001",
                restaurant_id="R001",
                name="Masala Dosa",
                veg_type="veg",
                jain_friendly=False,
                spice_level=2,
                allergens=[],
                price=300,
                prep_minutes=15,
                rating=Decimal("4.6"),
                is_available=True,
            )
        )
    db_session.commit()


def _register(client, *, diet: str = "veg", allergens: list[str] | None = None, budget: int = 250) -> tuple[str, dict]:
    email = f"qareg-{uuid.uuid4().hex[:10]}@example.com"
    res = client.post(
        "/api/auth/register",
        json={
            "name": "QA User",
            "email": email,
            "password": "StrongPassword!123",
            "city": "Bengaluru",
            "delivery_address": "10 MG Road, Bengaluru",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["access_token"], body["user"]


def test_mcp_token_cannot_patch_profile_or_bypass_scopes(api_client, db_session) -> None:
    _seed_qa_catalog(db_session)
    jwt_tok, _ = _register(api_client, diet="veg", allergens=["peanut"], budget=250)

    # Full-scope MCP token still MUST NOT modify user diet/allergens/budget via PATCH /api/profile.
    full_mcp = api_client.post(
        "/api/auth/mcp-tokens",
        headers={"Authorization": f"Bearer {jwt_tok}"},
        json={"label": "full", "scopes": ["mcp:read", "mcp:order"]},
    )
    assert full_mcp.status_code == 201
    full_tok = full_mcp.json()["token"]

    patch_attempt = api_client.patch(
        "/api/profile",
        headers={"Authorization": f"Bearer {full_tok}"},
        json={"diet": "nonveg", "allergens": [], "default_budget": 99999},
    )
    assert patch_attempt.status_code == 403
    assert patch_attempt.json()["error"]["code"] == "JWT_REQUIRED"

    # Profile remains unchanged.
    prof = api_client.get("/api/profile", headers={"Authorization": f"Bearer {full_tok}"})
    assert prof.status_code == 200
    assert prof.json()["profile"]["diet"] == "veg"
    assert prof.json()["profile"]["allergens"] == ["peanut"]
    assert prof.json()["profile"]["default_budget"] == 250

    # Read-only MCP token can read but CANNOT mutate cart, preview, place, or cancel orders.
    ro_mcp = api_client.post(
        "/api/auth/mcp-tokens",
        headers={"Authorization": f"Bearer {jwt_tok}"},
        json={"label": "readonly", "scopes": ["mcp:read"]},
    )
    assert ro_mcp.status_code == 201
    ro_tok = ro_mcp.json()["token"]

    assert api_client.get("/api/cart", headers={"Authorization": f"Bearer {ro_tok}"}).status_code == 200
    assert api_client.get("/api/orders", headers={"Authorization": f"Bearer {ro_tok}"}).status_code == 200
    assert api_client.get("/api/suggestions", headers={"Authorization": f"Bearer {ro_tok}"}).status_code == 200

    for method, path, body in (
        ("POST", "/api/cart/items", {"dish_id": "D0001", "quantity": 1}),
        ("POST", "/api/checkout/preview", None),
        ("POST", "/api/checkout/place-order", {"confirmation_id": "tg_conf_fake"}),
        ("POST", f"/api/orders/{uuid.uuid4()}/cancel", {"reason": "test"}),
    ):
        resp = api_client.request(method, path, headers={"Authorization": f"Bearer {ro_tok}"}, json=body)
        assert resp.status_code == 403, f"{method} {path} returned {resp.status_code}: {resp.text}"
        assert resp.json()["error"]["code"] == "INSUFFICIENT_SCOPE"


def test_group_join_preserves_authenticated_user_safety_floor_and_state_guard(api_client, db_session) -> None:
    _seed_qa_catalog(db_session)
    host_tok, _ = _register(api_client, diet="veg", allergens=[], budget=200)
    mem_tok, _ = _register(api_client, diet="veg", allergens=["peanut"], budget=500)

    created = api_client.post(
        "/api/groups",
        headers={"Authorization": f"Bearer {host_tok}"},
        json={"restaurant_id": "R001", "title": "QA Floor Test"},
    )
    assert created.status_code == 201
    pub_id = created.json()["group"]["public_id"]
    invite_tok = created.json()["invite_token"]

    # Member tries to weaken veg -> nonveg and clear peanuts -> backend enforces safety floor!
    joined = api_client.post(
        f"/api/groups/{pub_id}/join",
        headers={"Authorization": f"Bearer {mem_tok}"},
        json={"invite_token": invite_tok, "diet": "nonveg", "allergens": []},
    )
    assert joined.status_code == 201, joined.text
    me_entry = next(m for m in joined.json()["group"]["members"] if m["is_current_actor"])
    assert me_entry["diet"] == "veg"
    assert "peanut" in me_entry["allergens"]

    # Add item, preview, then drift price in DB -> approval MUST reject and invalidate!
    assert (
        api_client.post(
            f"/api/groups/{pub_id}/items",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 201
    )
    prev = api_client.post(f"/api/groups/{pub_id}/checkout/preview", headers={"Authorization": f"Bearer {host_tok}"})
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert prev.json()["requires_budget_override"] is True

    orig_price = db_session.execute(text("SELECT price FROM dishes WHERE id = 'D0001'")).scalar_one()
    try:
        db_session.execute(text("UPDATE dishes SET price = :p WHERE id = 'D0001'"), {"p": orig_price + 50})
        db_session.commit()
        approve = api_client.post(
            f"/api/groups/{pub_id}/checkout/approve-budget-override",
            headers={"Authorization": f"Bearer {host_tok}"},
            json={"confirmation_id": conf_id},
        )
        assert approve.status_code == 409
        assert approve.json()["error"]["code"] == "CART_MODIFIED_AFTER_PREVIEW"
    finally:
        db_session.execute(text("UPDATE dishes SET price = :p WHERE id = 'D0001'"), {"p": orig_price})
        db_session.commit()


def test_weather_hardening_invalid_coords_nan_and_missing_timestamp() -> None:
    clear_weather_cache()
    settings = get_settings()

    # Invalid coordinates rejected without hitting upstream.
    bad_lat = get_city_weather("Bengaluru", settings, user_lat=120.0, user_lng=77.5)
    assert bad_lat.available is False and bad_lat.source == "unavailable"

    bad_nan = get_city_weather("Bengaluru", settings, user_lat=math.nan, user_lng=77.5)
    assert bad_nan.available is False and bad_nan.source == "unavailable"

    # Malformed non-object JSON handled cleanly.
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=["oops"]))) as hc:
        w = get_city_weather("Bengaluru", settings, http_client=hc)
        assert w.available is False and w.source == "unavailable"

    # Non-finite temperature rejected cleanly.
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, content=b'{"current":{"temperature_2m":NaN,"time":"2026-12-26T05:00"}}', headers={"content-type": "application/json"})
        )
    ) as hc:
        w_nan = get_city_weather("Bengaluru", settings, http_client=hc)
        assert w_nan.available is False and w_nan.source == "unavailable"

    # Missing timestamp stays None instead of fabricating current UTC time.
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, json={"current": {"temperature_2m": 24.0, "precipitation": 0.0, "weather_code": 1, "cloud_cover": 20}})
        )
    ) as hc:
        w_notime = get_city_weather("Chennai", settings, http_client=hc)
        assert w_notime.available is True and w_notime.observed_at is None
        clear_weather_cache()

    # HTTP 429 handled gracefully.
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(429))) as hc:
        w_429 = get_city_weather("Pune", settings, http_client=hc)
        assert w_429.available is False and w_429.source == "unavailable"


def test_login_unknown_email_returns_401(api_client) -> None:
    res = api_client.post(
        "/api/auth/login",
        json={"email": f"nobody-{uuid.uuid4().hex[:8]}@example.com", "password": "WrongPassword!1"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_httponly_cookie_csrf_security_headers_and_prod_validator(api_client) -> None:
    email = f"cookie-{uuid.uuid4().hex[:10]}@example.com"
    reg = api_client.post(
        "/api/auth/register",
        json={
            "name": "Cookie User",
            "email": email,
            "password": "StrongPassword!123",
            "city": "Bengaluru",
            "delivery_address": "10 MG Road, Bengaluru",
            "diet": "veg",
        },
    )
    assert reg.status_code == 201, reg.text
    set_cookie_header = " ".join(reg.headers.get_list("set-cookie")).lower()
    assert "twiggy_access_token=" in set_cookie_header and "httponly" in set_cookie_header
    assert "twiggy_csrf_token=" in set_cookie_header
    assert reg.headers.get("x-content-type-options") == "nosniff"
    assert reg.headers.get("x-frame-options") == "DENY"
    assert reg.headers.get("cache-control") == "no-store"

    # Cookie-only GET works.
    assert api_client.get("/api/auth/me").status_code == 200

    # Cookie-only unsafe PATCH WITHOUT X-CSRF-Token is blocked!
    no_csrf = api_client.patch("/api/profile", json={"name": "Blocked"})
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_VALIDATION_FAILED"

    # Cookie-only unsafe PATCH WITH matching X-CSRF-Token succeeds!
    csrf_val = api_client.cookies.get("twiggy_csrf_token")
    assert csrf_val
    with_csrf = api_client.patch(
        "/api/profile",
        headers={"X-CSRF-Token": csrf_val},
        json={"name": "Updated Cookie User"},
    )
    assert with_csrf.status_code == 200
    assert with_csrf.json()["name"] == "Updated Cookie User"

    # Logout with CSRF revokes session & clears cookies.
    lo = api_client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_val})
    assert lo.status_code == 200
    api_client.cookies.clear()

    # Request body > MAX_REQUEST_BODY_BYTES returns 413 cleanly.
    big = api_client.post("/api/auth/login", content=b"{" + b" " * 2_000_000 + b"}", headers={"Content-Type": "application/json"})
    assert big.status_code == 413

    # Production config validator rejects unsafe defaults.
    from app.core.config import Settings

    base = get_settings()
    unsafe_prod = base.model_copy(
        update={
            "app_env": "production",
            "jwt_secret_key": "replace_with_short",
            "internal_service_secret": "change_me",
            "cors_origins": ["*"],
            "cookie_secure": False,
            "redis_url": "",
            "order_sim_enabled": True,
        }
    )
    try:
        unsafe_prod.validate_production_safety()
        raise AssertionError("Expected validate_production_safety() to fail on unsafe prod config")
    except ValueError as exc:
        msg = str(exc)
        for token in ("JWT_SECRET_KEY", "INTERNAL_SERVICE_SECRET", "CORS_ORIGINS", "COOKIE_SECURE", "REDIS_URL", "ORDER_SIM_ENABLED"):
            assert token in msg, f"Missing {token} in {msg}"

    # Open-Meteo free tier fails closed in APP_ENV=production without commercial key/acknowledgement.
    clear_weather_cache()
    prod_weather = base.model_copy(
        update={
            "app_env": "production",
            "weather_enabled": True,
            "open_meteo_base_url": "https://api.open-meteo.com/v1/forecast",
            "open_meteo_api_key": "",
            "weather_license_acknowledged": False,
        }
    )
    w = get_city_weather("Bengaluru", prod_weather)
    assert w.available is False and w.source == "unavailable"
    assert "license" in (w.reason or "").lower()
    _ = Settings

