"""Unit and integration tests for POST /api/auth/google (Google Identity Services ID token)."""

from __future__ import annotations

import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.user import User


def _register_password_user(client: TestClient, email: str) -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "name": "Existing User",
            "email": email,
            "password": "OriginalPassword!123",
            "city": "Pune",
            "delivery_address": "1 FC Road, Pune",
            "diet": "jain",
            "allergens": ["peanut"],
            "default_budget": 750,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_google_login_not_configured_returns_503(api_client: TestClient, monkeypatch) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_client_id", "")
    res = api_client.post("/api/auth/google", json={"credential": "fake.jwt.token"})
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "GOOGLE_AUTH_NOT_CONFIGURED"


def test_google_login_rejects_invalid_token_issuer_and_unverified_email(
    api_client: TestClient, monkeypatch
) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_client_id", "12345.apps.googleusercontent.com")

    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        side_effect=ValueError("Invalid audience"),
    ):
        r_bad = api_client.post("/api/auth/google", json={"credential": "bad-token"})
    assert r_bad.status_code == 401
    assert r_bad.json()["error"]["code"] == "INVALID_GOOGLE_TOKEN"

    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value={
            "iss": "https://evil.example.com",
            "email": "spoof@example.com",
            "email_verified": True,
            "name": "Spoof",
        },
    ):
        r_iss = api_client.post("/api/auth/google", json={"credential": "bad-iss"})
    assert r_iss.status_code == 401
    assert r_iss.json()["error"]["code"] == "INVALID_GOOGLE_TOKEN"

    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value={
            "iss": "https://accounts.google.com",
            "email": "unverified@example.com",
            "email_verified": False,
            "name": "Unverified",
        },
    ):
        r_unv = api_client.post("/api/auth/google", json={"credential": "unverified-tok"})
    assert r_unv.status_code == 401
    assert r_unv.json()["error"]["code"] == "GOOGLE_EMAIL_NOT_VERIFIED"


def test_google_login_creates_new_user_and_matches_login_contract(
    api_client: TestClient, db_session: Session, monkeypatch
) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_client_id", "12345.apps.googleusercontent.com")

    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value={
            "iss": "https://accounts.google.com",
            "email": "New.Google@Example.COM",
            "email_verified": True,
            "name": "Priya Nair",
        },
    ) as mock_verify:
        res = api_client.post("/api/auth/google", json={"credential": "valid-google-id-token"})

    assert res.status_code == 200, res.text
    mock_verify.assert_called_once()
    assert mock_verify.call_args[0][0] == "valid-google-id-token"
    assert mock_verify.call_args[0][2] == "12345.apps.googleusercontent.com"

    body = res.json()
    assert set(body.keys()) == {"access_token", "token_type", "expires_at", "user"}
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "new.google@example.com"
    assert body["user"]["name"] == "Priya Nair"
    assert "password_hash" not in body["user"]
    assert body["user"]["profile"]["diet"] == "veg"

    # Stored password hash must be random Argon2id (never empty or plaintext).
    user = db_session.execute(
        select(User).where(User.email == "new.google@example.com")
    ).scalar_one()
    assert user.password_hash.startswith("$argon2id$")

    # Returned JWT works on /api/auth/me and can be revoked on logout.
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert api_client.get("/api/auth/me", headers=headers).status_code == 200
    assert api_client.post("/api/auth/logout", headers=headers).status_code == 200
    assert api_client.get("/api/auth/me", headers=headers).status_code == 401


def test_google_login_reuses_existing_user_and_blocks_inactive(
    api_client: TestClient, db_session: Session, monkeypatch
) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_client_id", "12345.apps.googleusercontent.com")

    reg = _register_password_user(api_client, "existing-google@example.com")
    uid = uuid.UUID(reg["user"]["id"])
    orig_hash = db_session.get(User, uid).password_hash

    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value={
            "iss": "accounts.google.com",
            "email": "existing-google@example.com",
            "email_verified": True,
            "name": "Different Google Name",
        },
    ):
        res = api_client.post("/api/auth/google", json={"credential": "valid-existing-tok"})

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["id"] == reg["user"]["id"]
    assert body["user"]["profile"]["diet"] == "jain"
    assert body["user"]["profile"]["allergens"] == ["peanut"]
    assert body["user"]["profile"]["default_budget"] == 750
    db_session.refresh(db_session.get(User, uid))
    assert db_session.get(User, uid).password_hash == orig_hash

    # Inactive accounts must be rejected.
    user = db_session.get(User, uid)
    user.is_active = False
    db_session.commit()
    with patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value={
            "iss": "https://accounts.google.com",
            "email": "existing-google@example.com",
            "email_verified": True,
            "name": "Existing User",
        },
    ):
        blocked = api_client.post("/api/auth/google", json={"credential": "valid-inactive-tok"})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_INACTIVE"
