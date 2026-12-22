"""Isolated evaluation user provisioning (uses real /api/auth/register & login)."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class EvalUser:
    user_id: str
    email: str
    jwt_token: str


def create_isolated_eval_user(
    commerce_api_url: str,
    *,
    tag: str,
    diet: str,
    allergens: list[str] | tuple[str, ...],
    city: str,
    budget: int | None = None,
) -> EvalUser:
    """Register + login a fresh isolated user via Commerce API (never exposes password)."""
    email = f"eval-{tag}-{uuid.uuid4().hex[:10]}@example.com"
    password = f"Eval!{secrets.token_urlsafe(18)}"
    with httpx.Client(timeout=15.0) as client:
        reg = client.post(
            f"{commerce_api_url}/api/auth/register",
            json={
                "name": f"Eval User {tag}",
                "email": email,
                "password": password,
                "city": city,
                "delivery_address": f"100 Eval Avenue, {city}",
                "diet": diet,
                "allergens": list(allergens),
                "default_budget": budget,
            },
        )
        reg.raise_for_status()
        reg_body = reg.json()

        login = client.post(
            f"{commerce_api_url}/api/auth/login",
            json={"email": email, "password": password},
        )
        login.raise_for_status()
        login_body = login.json()

    return EvalUser(
        user_id=str(reg_body["user"]["id"]),
        email=email,
        jwt_token=str(login_body["access_token"]),
    )


def parse_sse_text(body: str) -> list[tuple[str, dict]]:
    import json

    events: list[tuple[str, dict]] = []
    cur_ev: str | None = None
    cur_data: list[str] = []
    for raw in body.splitlines():
        line = raw.rstrip("\r")
        if not line:
            if cur_ev and cur_data:
                events.append((cur_ev, json.loads("\n".join(cur_data))))
            cur_ev = None
            cur_data = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            cur_ev = line[len("event:") :].strip()
        elif line.startswith("data:"):
            cur_data.append(line[len("data:") :].strip())
    if cur_ev and cur_data:
        events.append((cur_ev, json.loads("\n".join(cur_data))))
    return events
