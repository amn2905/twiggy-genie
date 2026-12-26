"""Tests for structured response builder, natural speech_text, and optional server STT proxy."""

from __future__ import annotations

import base64
import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.response_builder import allergen_phrase, build_structured_response
from app.api.deps import AuthenticatedSession, get_authenticated_session, get_db, get_http_client
from app.config import Settings, get_settings
from app.main import create_app
from app.mcp.token_bridge import AuthenticatedUserContext


def test_dish_detail_speech_and_conservative_allergen_wording():
    res = build_structured_response(
        message="Here is Medu Vada (Dish ID D0007) from Chaat Hub 1 (R001).\n| Item | Details |\n|---|---|\n| Price | ₹286 |",
        user_message="Tell me about Medu Vada",
        response_language="en",
        conversation_state="IDLE",
        tool_results=[
            (
                "get_menu",
                {
                    "restaurant": {"id": "R001", "name": "Chaat Hub 1", "cuisine": "South Indian", "is_open": True},
                    "total_dishes": 2,
                    "dishes": [
                        {
                            "id": "D0007",
                            "name": "Medu Vada",
                            "price_inr": 286,
                            "veg_type": "veg",
                            "jain_friendly": True,
                            "spice_level": 2,
                            "allergens": [],
                            "prep_minutes": 20,
                            "rating": 4.8,
                            "is_available": True,
                        },
                        {
                            "id": "D0008",
                            "name": "Idli Sambar",
                            "price_inr": 199,
                            "veg_type": "veg",
                            "jain_friendly": False,
                            "spice_level": 2,
                            "allergens": None,
                            "prep_minutes": 15,
                            "rating": 4.5,
                            "is_available": False,
                        },
                    ],
                },
            )
        ],
    )

    assert res.response_type == "dish_detail"
    assert res.structured_data["dish"]["name"] == "Medu Vada"
    assert res.structured_data["dish"]["allergens"] == []
    assert res.structured_data["similar_dishes"][0]["allergens"] is None
    assert res.structured_data["similar_dishes"][0]["is_available"] is False
    assert "D0007" not in res.speech_text
    assert "R001" not in res.speech_text
    assert "|" not in res.speech_text
    assert "286 rupees" in res.speech_text
    assert "mild" in res.speech_text.lower()
    assert "allergen-free" not in res.speech_text.lower()
    assert any(a.action_type == "add_to_cart" for a in res.suggested_actions)

    # Strict conservative allergen wording checks
    assert allergen_phrase(None) == "Allergen information is unavailable."
    assert allergen_phrase([]) == "No allergens listed by the restaurant."
    assert "allergen-free" not in allergen_phrase([]).lower()
    assert allergen_phrase(["peanuts"]) == "Contains peanuts."


def test_hinglish_and_hindi_speech_generation_and_no_unconfirmed_order_claim():
    sr = build_structured_response(
        message="Yeh rahe options!",
        user_message="Mujhe Chaat Hub ka menu dikhao",
        response_language="hinglish",
        conversation_state="IDLE",
        tool_results=[
            (
                "get_menu",
                {
                    "restaurant": {"id": "R001", "name": "Chaat Hub 1", "cuisine": "Street Food"},
                    "total_dishes": 2,
                    "dishes": [
                        {"id": "D0001", "name": "Pani Puri", "price_inr": 120, "veg_type": "veg", "allergens": []},
                        {"id": "D0002", "name": "Aloo Tikki", "price_inr": 150, "veg_type": "veg", "allergens": []},
                    ],
                },
            )
        ],
    )
    assert sr.response_type == "menu"
    assert sr.response_language == "hinglish"
    assert "Chaat Hub 1" in sr.speech_text
    assert "D0001" not in sr.speech_text

    # Order preview MUST NOT announce successful placement.
    prev = build_structured_response(
        message="Preview ready",
        user_message="preview my order",
        response_language="en",
        conversation_state="AWAITING_ORDER_CONFIRMATION",
        tool_results=[
            (
                "preview_order",
                {
                    "restaurant_name": "Chaat Hub 1",
                    "final_total_inr": 321,
                    "confirmation_id": "tg_conf_should_never_leak",
                },
            )
        ],
    )
    assert prev.response_type == "order_preview"
    assert "tg_conf_" not in prev.speech_text
    assert "placed" not in prev.speech_text.lower()
    assert "confirm explicitly" in prev.speech_text.lower()

    # Raw text cleaner removes markdown tables, JSON blocks, and catalog IDs.
    txt = build_structured_response(
        message="Result (Dish ID D0007) ```json\n{\"secret\":1}\n```\n| A | B |\n|---|---|\n| 1 | 2 |\nTotal ₹250.",
        user_message="info",
        response_language="hi",
        conversation_state="IDLE",
        tool_results=[],
    )
    assert "D0007" not in txt.speech_text
    assert "secret" not in txt.speech_text
    assert "|" not in txt.speech_text
    assert "250 रुपये" in txt.speech_text


def _make_fake_session() -> AuthenticatedSession:
    return AuthenticatedSession(
        raw_jwt="fake.jwt.tok",
        user=AuthenticatedUserContext(
            user_id=uuid.uuid4(),
            name="Voice Tester",
            email="voice@example.com",
            diet="veg",
            allergens=["peanuts"],
            city="Lucknow",
            default_address="1 Test Road",
            default_budget=500,
            lat=None,
            lng=None,
            preferred_language="hinglish",
        ),
    )


def _stt_test_client(stt_api_key: str, transport: httpx.AsyncBaseTransport | None = None):
    cfg = Settings(
        GENIE_DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/twiggy_genie_test",
        GENIE_ENCRYPTION_KEY="cWEtb25seS1mZXJuZXQta2V5LTMyLWJ5dGVzLTIwMjY=",
        GENIE_STT_API_KEY=stt_api_key,
        GENIE_STT_BASE_URL="https://stt.example.test/v1",
        GENIE_STT_MODEL="whisper-test",
    )
    app = create_app(settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_authenticated_session] = _make_fake_session
    app.dependency_overrides[get_db] = lambda: iter([SimpleNamespace()])
    mock_transport = transport or httpx.MockTransport(
        lambda _req: httpx.Response(500, json={"error": "unexpected upstream call"})
    )

    async def _fake_client():
        async with httpx.AsyncClient(transport=mock_transport) as c:
            yield c

    app.dependency_overrides[get_http_client] = _fake_client
    return TestClient(app)


def test_server_stt_consent_unconfigured_mime_and_proxy():
    sample_b64 = base64.b64encode(b"fake-audio-bytes-123456").decode("ascii")

    # Without consent -> 400
    c_off = _stt_test_client("")
    r1 = c_off.post(
        "/api/genie/stt/transcribe",
        json={"audio_base64": sample_b64, "mime_type": "audio/webm", "consent": False},
    )
    assert r1.status_code == 400

    # With consent but no server key configured -> honest 503
    r2 = c_off.post(
        "/api/genie/stt/transcribe",
        json={"audio_base64": sample_b64, "mime_type": "audio/webm", "consent": True},
    )
    assert r2.status_code == 503

    # Configured mock transport
    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["auth"] = req.headers.get("authorization")
        return httpx.Response(200, json={"text": "Mujhe masala dosa chahiye", "language": "hi"})

    c_on = _stt_test_client("test-stt-server-only-key", transport=httpx.MockTransport(handler))
    r_bad_mime = c_on.post(
        "/api/genie/stt/transcribe",
        json={"audio_base64": sample_b64, "mime_type": "text/html", "consent": True},
    )
    assert r_bad_mime.status_code == 415

    r_ok = c_on.post(
        "/api/genie/stt/transcribe",
        json={
            "audio_base64": sample_b64,
            "mime_type": "audio/webm",
            "language": "hi-IN",
            "consent": True,
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["text"] == "Mujhe masala dosa chahiye"
    assert body["confidence"] is None
    assert captured["auth"] == "Bearer test-stt-server-only-key"
    assert "test-stt-server-only-key" not in r_ok.text
