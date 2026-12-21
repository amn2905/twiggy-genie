"""Phase 2 tests: auth, profiles, JWT logout revocation, MCP tokens, and eval tokens."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import JWT_AUDIENCE, JWT_ISSUER, sha256_hex
from app.models.user import McpToken, User
from tests.conftest import TEST_INTERNAL_SECRET, TEST_JWT_SECRET


def _register(client: TestClient, email: str, **overrides) -> dict:
    payload = {
        "name": "Asha Rao",
        "email": email,
        "password": "StrongPassword!123",
        "city": "Bengaluru",
        "delivery_address": "12 MG Road, Bengaluru",
        "diet": "veg",
        "allergens": ["peanuts"],
        "default_budget": 500,
    }
    payload.update(overrides)
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_register_duplicate_login_and_wrong_password(api_client: TestClient, db_session: Session) -> None:
    data = _register(api_client, "asha@example.com")
    assert data["token_type"] == "bearer"
    assert data["user"]["profile"]["allergens"] == ["peanut"]
    assert "password_hash" not in data["user"]

    # Stored hash must be Argon2id, never plaintext.
    user = db_session.execute(select(User).where(User.email == "asha@example.com")).scalar_one()
    assert user.password_hash.startswith("$argon2id$")

    # Duplicate email rejected (case-insensitive).
    dup = api_client.post(
        "/api/auth/register",
        json={
            "name": "Asha Two",
            "email": "ASHA@EXAMPLE.COM",
            "password": "StrongPassword!123",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"

    # Successful login.
    login_ok = api_client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "StrongPassword!123"},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["access_token"]

    # Wrong password rejected generically.
    login_bad = api_client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "WrongPassword!"},
    )
    assert login_bad.status_code == 401
    assert login_bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_expired_jwt_logout_revocation_and_inactive_account(
    api_client: TestClient, db_session: Session
) -> None:
    reg = _register(api_client, "session@example.com")
    token = reg["access_token"]
    user_id = uuid.UUID(reg["user"]["id"])
    headers = {"Authorization": f"Bearer {token}"}

    me = api_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200

    # Logout genuinely revokes the JWT jti.
    out = api_client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert out.json()["status"] == "logged_out"

    after_logout = api_client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401
    assert after_logout.json()["error"]["code"] == "TOKEN_REVOKED"

    # Expired JWT rejected.
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": str(user_id),
            "email": "session@example.com",
            "jti": str(uuid.uuid4()),
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(hours=1)).timestamp()),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "typ": "access",
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    exp_res = api_client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert exp_res.status_code == 401
    assert exp_res.json()["error"]["code"] == "TOKEN_EXPIRED"

    # Inactive account rejected on login.
    user = db_session.get(User, user_id)
    assert user is not None
    user.is_active = False
    db_session.commit()
    inactive_login = api_client.post(
        "/api/auth/login",
        json={"email": "session@example.com", "password": "StrongPassword!123"},
    )
    assert inactive_login.status_code == 403
    assert inactive_login.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_profile_update_and_user_isolation(api_client: TestClient) -> None:
    u1 = _register(api_client, "u1@example.com", diet="veg", allergens=["peanut"], default_budget=400)
    u2 = _register(api_client, "u2@example.com", diet="nonveg", allergens=[], default_budget=1500)
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    patched = api_client.patch(
        "/api/profile",
        headers=h1,
        json={
            "name": "Asha Updated",
            "phone": "+919900000001",
            "diet": "eggetarian",
            "allergens": ["tree nuts", "milk"],
            "default_budget": 650,
            "lat": 12.9716,
            "lng": 77.5946,
        },
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "Asha Updated"
    assert body["profile"]["diet"] == "eggetarian"
    assert body["profile"]["allergens"] == ["tree_nut", "dairy"]
    assert body["profile"]["default_budget"] == 650

    # User 2 profile must remain completely untouched.
    u2_profile = api_client.get("/api/profile", headers=h2).json()
    assert u2_profile["profile"]["diet"] == "nonveg"
    assert u2_profile["profile"]["allergens"] == []
    assert u2_profile["profile"]["default_budget"] == 1500


def test_mcp_token_lifecycle_and_internal_resolver(
    api_client: TestClient, db_session: Session
) -> None:
    u1 = _register(api_client, "mcp1@example.com", diet="jain", allergens=["gluten"])
    u2 = _register(api_client, "mcp2@example.com", diet="veg", allergens=[])
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    # Internal endpoint must NOT appear in public OpenAPI docs.
    openapi_paths = api_client.get("/openapi.json").json()["paths"]
    assert "/internal/auth/resolve-mcp-token" not in openapi_paths

    issued = api_client.post(
        "/api/auth/mcp-tokens",
        headers=h1,
        json={"label": "Claude Desktop", "expires_in_days": 7},
    )
    assert issued.status_code == 201
    raw_token = issued.json()["token"]
    token_id = issued.json()["metadata"]["id"]
    assert raw_token.startswith("tg_mcp_")
    assert "token_hash" not in issued.json()["metadata"]

    # DB persists SHA-256 hash only, never raw token.
    row = db_session.get(McpToken, uuid.UUID(token_id))
    assert row is not None
    assert row.token_hash == sha256_hex(raw_token)
    assert row.token_hash != raw_token

    # MCP token cannot mint/manage other MCP tokens (requires session JWT).
    escalate = api_client.post(
        "/api/auth/mcp-tokens",
        headers={"Authorization": f"Bearer {raw_token}"},
        json={"label": "Should Fail"},
    )
    assert escalate.status_code == 403

    # Internal endpoint rejects missing/wrong secret.
    assert api_client.post("/internal/auth/resolve-mcp-token", json={"token": raw_token}).status_code == 401
    assert (
        api_client.post(
            "/internal/auth/resolve-mcp-token",
            headers={"X-Internal-Service-Secret": "wrong-secret-value"},
            json={"token": raw_token},
        ).status_code
        == 401
    )

    # Internal endpoint resolves valid token cleanly and omits hashes.
    resolved = api_client.post(
        "/internal/auth/resolve-mcp-token",
        headers={"X-Internal-Service-Secret": TEST_INTERNAL_SECRET},
        json={"token": raw_token},
    )
    assert resolved.status_code == 200
    rbody = resolved.json()
    assert rbody["user_id"] == u1["user"]["id"]
    assert rbody["diet"] == "jain"
    assert rbody["allergens"] == ["gluten"]
    assert "token_hash" not in rbody
    assert "password_hash" not in rbody

    # User 2 cannot revoke User 1's token.
    cross_del = api_client.delete(f"/api/auth/mcp-tokens/{token_id}", headers=h2)
    assert cross_del.status_code == 404

    # Listing returns non-secret metadata only.
    listing = api_client.get("/api/auth/mcp-tokens", headers=h1)
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert "token_hash" not in listing.json()[0]

    # Revoke token; internal resolver must reject immediately.
    rev = api_client.delete(f"/api/auth/mcp-tokens/{token_id}", headers=h1)
    assert rev.status_code == 200
    assert rev.json()["revoked_at"] is not None

    after_rev = api_client.post(
        "/internal/auth/resolve-mcp-token",
        headers={"X-Internal-Service-Secret": TEST_INTERNAL_SECRET},
        json={"token": raw_token},
    )
    assert after_rev.status_code == 401
    assert after_rev.json()["error"]["code"] == "TOKEN_REVOKED"

    # Expired MCP token rejected.
    row.revoked_at = None
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    after_exp = api_client.post(
        "/internal/auth/resolve-mcp-token",
        headers={"X-Internal-Service-Secret": TEST_INTERNAL_SECRET},
        json={"token": raw_token},
    )
    assert after_exp.status_code == 401
    assert after_exp.json()["error"]["code"] == "TOKEN_EXPIRED"

    # Short-lived expires_in_minutes support (used by Genie ephemeral MCP bridge).
    before_short = datetime.now(timezone.utc)
    short_issued = api_client.post(
        "/api/auth/mcp-tokens",
        headers=h1,
        json={"label": "genie-ephemeral-test", "expires_in_minutes": 10},
    )
    assert short_issued.status_code == 201
    short_row = db_session.get(McpToken, uuid.UUID(short_issued.json()["metadata"]["id"]))
    assert short_row is not None
    ttl_seconds = (short_row.expires_at - before_short).total_seconds()
    assert 540 <= ttl_seconds <= 660


def test_eval_token_contract_fresh_users_and_validation(
    api_client: TestClient, db_session: Session
) -> None:
    res1 = api_client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Lucknow", "budget": 500},
    )
    assert res1.status_code == 201
    body1 = res1.json()
    # Exact required response shape: only {"token": "..."}
    assert set(body1.keys()) == {"token"}
    assert body1["token"].startswith("tg_mcp_")

    res2 = api_client.post(
        "/api/eval/token",
        json={"diet": "eggetarian", "allergens": ["shellfish"], "city": "Bengaluru", "budget": 800},
    )
    assert res2.status_code == 201
    body2 = res2.json()
    assert body2["token"] != body1["token"]

    # Both resolve to completely distinct fresh users with exact persisted profiles.
    r1 = api_client.post(
        "/internal/auth/resolve-mcp-token",
        headers={"X-Internal-Service-Secret": TEST_INTERNAL_SECRET},
        json={"token": body1["token"]},
    ).json()
    r2 = api_client.post(
        "/internal/auth/resolve-mcp-token",
        headers={"X-Internal-Service-Secret": TEST_INTERNAL_SECRET},
        json={"token": body2["token"]},
    ).json()
    assert r1["user_id"] != r2["user_id"]
    assert r1["diet"] == "veg"
    assert r1["allergens"] == ["peanut"]
    assert r1["city"] == "Lucknow"
    assert r1["default_budget"] == 500
    assert r2["diet"] == "eggetarian"
    assert r2["allergens"] == ["shellfish"]
    assert r2["city"] == "Bengaluru"
    assert r2["default_budget"] == 800

    # Invalid diet or negative budget rejected cleanly.
    bad_diet = api_client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "allergens": [], "city": "Pune", "budget": 400},
    )
    assert bad_diet.status_code == 422
    bad_budget = api_client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": [], "city": "Pune", "budget": -100},
    )
    assert bad_budget.status_code == 422

    # Raw tokens are never stored in DB.
    assert (
        db_session.execute(select(McpToken).where(McpToken.token_hash == body1["token"])).scalar_one_or_none()
        is None
    )
