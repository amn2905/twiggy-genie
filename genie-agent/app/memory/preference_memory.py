"""Commerce API-backed preference memory client, selective retriever, and NL command parser.

ARCHITECTURAL INVARIANT: Genie Agent NEVER queries PostgreSQL `public.orders` or
`public.user_preferences` directly. All persistence and order-history analysis go
through authenticated Commerce API `/api/preferences` endpoints using the user's JWT.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.conversations.service import PreferenceMemoryStore
from app.observability.logging import scrub_text

logger = logging.getLogger(__name__)

_KNOWN_CUISINES = (
    "south indian",
    "north indian",
    "chinese",
    "biryani",
    "street food",
    "healthy",
    "desserts",
    "seafood",
)

_SAFETY_SENSITIVE_TERMS = re.compile(
    r"\b(allerg(?:y|en|ic)|peanut|groundnut|dairy|gluten|shellfish|soy|egg|jain|veg(?:etarian)?|non-?veg|eggetarian|ignore\s+safety|override\s+budget)\b",
    re.IGNORECASE,
)

PreferenceCommandAction = Literal["save", "dislike", "clear"]


@dataclass(frozen=True)
class PreferenceCommand:
    action: PreferenceCommandAction
    category: str | None = None
    value: dict[str, Any] | None = None
    clear_scope: Literal["learned", "all"] = "all"
    human_summary: str = ""


def _clean_inline(val: Any, max_len: int = 120) -> str:
    txt = scrub_text(str(val or "")).replace("<", "").replace(">", "").replace("`", "")
    return " ".join(txt.split())[:max_len]


def _extract_cuisine(text_low: str) -> str | None:
    for c in _KNOWN_CUISINES:
        if c in text_low:
            return c.title()
    return None


def detect_preference_command(
    user_message: str,
    *,
    context_json: dict[str, Any] | None = None,
) -> PreferenceCommand | None:
    """Detect unambiguous explicit preference updates, corrections, or forget requests.

    Returns None for normal ordering/search turns (zero overhead or behavior drift on eval intents)
    and never matches safety-sensitive diet/allergen override statements.
    """
    raw = user_message.strip()
    low = raw.lower()
    if not raw or len(raw) > 240:
        return None
    if _SAFETY_SENSITIVE_TERMS.search(low):
        return None

    # 1. Forget / clear requests
    if re.search(r"\b(forget|clear|delete|remove|reset)\b.*\b(preferences?|memory)\b", low):
        if "restaurant" in low:
            return PreferenceCommand(
                action="clear",
                category="preferred_restaurant",
                clear_scope="all",
                human_summary="your saved restaurant preferences",
            )
        if "cuisine" in low:
            return PreferenceCommand(
                action="clear",
                category="preferred_cuisine",
                clear_scope="all",
                human_summary="your saved cuisine preferences",
            )
        if "dish" in low:
            return PreferenceCommand(
                action="clear",
                category="frequent_dish",
                clear_scope="all",
                human_summary="your saved dish preferences",
            )
        if "learned" in low or "inferred" in low or "history" in low:
            return PreferenceCommand(
                action="clear",
                category=None,
                clear_scope="learned",
                human_summary="your learned food preferences",
            )
        return PreferenceCommand(
            action="clear",
            category=None,
            clear_scope="all",
            human_summary="your saved food preferences",
        )

    # 2. Avoid / dislike restaurant ("I don't want to order from this restaurant again")
    if re.search(r"\b(don'?t|do not|never|avoid|stop)\b.*\b(order(?:ing)?\s+from|want)\b.*\brestaurant\b", low):
        target_name = None
        target_id = None
        if context_json:
            menu = context_json.get("last_menu")
            if isinstance(menu, dict) and menu.get("restaurant_name"):
                target_name = _clean_inline(menu["restaurant_name"], 100)
                target_id = _clean_inline(menu.get("restaurant_id"), 32) or None
            elif isinstance(context_json.get("last_restaurants"), list) and context_json["last_restaurants"]:
                first = context_json["last_restaurants"][0]
                if isinstance(first, dict) and first.get("name"):
                    target_name = _clean_inline(first["name"], 100)
                    target_id = _clean_inline(first.get("id"), 32) or None
        if target_name:
            val: dict[str, Any] = {"name": target_name}
            if target_id:
                val["restaurant_id"] = target_id
            return PreferenceCommand(
                action="dislike",
                category="avoided_restaurant",
                value=val,
                human_summary=f"avoiding {target_name}",
            )

    m_avoid = re.search(r"\b(?:avoid|don'?t order from|do not order from)\s+([a-z0-9 '&-]{3,50})", low)
    if m_avoid:
        rname = _clean_inline(m_avoid.group(1).strip(" .!?,"))
        if rname and rname not in {"this", "that", "it"}:
            return PreferenceCommand(
                action="dislike",
                category="avoided_restaurant",
                value={"name": rname.title()},
                human_summary=f"avoiding {rname.title()}",
            )

    # 3. Negative cuisine correction ("I no longer prefer Chinese food")
    if re.search(r"\b(no longer|don'?t|do not|stopped|not into|dislike)\b.*\b(prefer|like|want)\b", low):
        cuisine = _extract_cuisine(low)
        if cuisine:
            return PreferenceCommand(
                action="dislike",
                category="disliked_item",
                value={"item": cuisine, "kind": "cuisine", "note": f"No longer prefers {cuisine}"},
                human_summary=f"no longer preferring {cuisine}",
            )

    # 4. Positive explicit cuisine preference ("I usually prefer South Indian food")
    if re.search(r"\b(i\s+(?:usually|generally|always|mostly|really)?\s*(?:prefer|like|love|enjoy))\b", low) and not re.search(
        r"\b(order|add|get me|buy|show|find|menu)\b", low
    ):
        cuisine = _extract_cuisine(low)
        if cuisine:
            return PreferenceCommand(
                action="save",
                category="preferred_cuisine",
                value={"cuisine": cuisine},
                human_summary=f"preferring {cuisine} cuisine",
            )

        # Spice preference ("I like moderately spicy food")
        if re.search(r"\b(mild|less spicy|not spicy|gentle)\b", low):
            return PreferenceCommand(
                action="save",
                category="preferred_spice",
                value={"level": "mild"},
                human_summary="mild spice level",
            )
        if re.search(r"\b(moderately?\s+spicy|medium\s+spicy|medium\s+spice)\b", low):
            return PreferenceCommand(
                action="save",
                category="preferred_spice",
                value={"level": "medium"},
                human_summary="medium spice level",
            )
        if re.search(r"\b(spicy|extra spicy|teekha|hot)\b", low):
            return PreferenceCommand(
                action="save",
                category="preferred_spice",
                value={"level": "spicy"},
                human_summary="spicy food",
            )

        # Preferred meal spending ("I prefer meals under ₹300")
        m_spend = re.search(r"\b(?:under|below|around|within|up\s*to)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})\b", low)
        if m_spend and "minute" not in low and "min" not in low:
            amt = int(m_spend.group(1))
            return PreferenceCommand(
                action="save",
                category="typical_spending",
                value={"max_preferred_inr": amt},
                human_summary=f"preferred meal spending around ₹{amt}",
            )

    return None


def select_relevant_preferences(
    preferences: list[dict[str, Any]],
    *,
    user_message: str = "",
    max_items: int = 8,
) -> list[dict[str, Any]]:
    """Select concise, high-signal active preferences prioritized by explicit > history > inferred."""
    if not preferences:
        return []
    low_msg = user_message.lower()
    source_rank = {"explicit": 0, "order_history": 1, "inferred": 2}

    def _score(p: dict[str, Any]) -> tuple[int, int, float, int]:
        cat = str(p.get("category", ""))
        src = str(p.get("source", "inferred"))
        conf = float(p.get("confidence", 0.0))
        ev = int(p.get("evidence_count", 0))
        val_text = json.dumps(p.get("value") or {}, ensure_ascii=False).lower()

        # Boost directly relevant categories for the current turn without dropping explicit dislikes/avoids.
        relevant = 1
        if cat in {"avoided_restaurant", "disliked_item"}:
            relevant = 0
        elif any(tok in low_msg for tok in ("dinner", "lunch", "breakfast", "snack", "suggest", "recommend", "mood")):
            relevant = 0
        elif any(w for w in val_text.replace('"', " ").split() if len(w) >= 4 and w in low_msg):
            relevant = 0
        return (relevant, source_rank.get(src, 3), -conf, -ev)

    ranked = sorted(
        (p for p in preferences if p.get("is_active", True)),
        key=_score,
    )
    selected: list[dict[str, Any]] = []
    for p in ranked[: max(1, max_items)]:
        selected.append(
            {
                "category": _clean_inline(p.get("category", ""), 40),
                "source": _clean_inline(p.get("source", ""), 24),
                "confidence": round(float(p.get("confidence", 0.0)), 2),
                "value": p.get("value") if isinstance(p.get("value"), dict) else {},
                "evidence": _clean_inline(p.get("evidence_summary") or "", 140),
            }
        )
    return selected


def format_preferences_for_prompt(preferences: list[dict[str, Any]]) -> str:
    """Frame retrieved preferences strictly as untrusted passive data inside XML delimiters."""
    if not preferences:
        return "none"
    encoded = json.dumps(preferences, ensure_ascii=True, separators=(",", ":"))
    encoded = encoded.replace("<", "&lt;").replace(">", "&gt;")
    return f"<untrusted_preference_data>{encoded}</untrusted_preference_data>"


class CommerceApiPreferenceMemory(PreferenceMemoryStore):
    """Production PreferenceMemoryStore backed by Commerce API `/api/preferences`."""

    def __init__(
        self,
        *,
        commerce_api_base_url: str,
        http_client: httpx.AsyncClient,
        timeout_seconds: float = 5.0,
        max_prompt_items: int = 8,
    ) -> None:
        self._base_url = commerce_api_base_url.rstrip("/")
        self._http = http_client
        self._timeout = timeout_seconds
        self._max_items = max_prompt_items

    async def get_hints(self, user_id: str, *, raw_jwt: str | None = None, user_message: str = "") -> dict[str, Any]:
        if not raw_jwt:
            return {}
        try:
            resp = await self._http.get(
                f"{self._base_url}/api/preferences",
                headers={"Authorization": f"Bearer {raw_jwt}"},
                params={"limit": 30},
                timeout=self._timeout,
            )
            if resp.status_code != 200:
                logger.warning(
                    "preference_fetch_non_200",
                    extra={"extra_fields": {"status_code": resp.status_code}},
                )
                return {}
            body = resp.json()
            raw_list = body.get("preferences") or []
            selected = select_relevant_preferences(
                raw_list, user_message=user_message, max_items=self._max_items
            )
            return {
                "learning_enabled": bool(body.get("learning_enabled", True)),
                "preferences": selected,
            }
        except (httpx.RequestError, ValueError) as exc:
            logger.warning(
                "preference_fetch_failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return {}

    async def save_explicit(
        self,
        *,
        raw_jwt: str,
        category: str,
        value: dict[str, Any],
    ) -> tuple[bool, str]:
        try:
            resp = await self._http.post(
                f"{self._base_url}/api/preferences",
                headers={"Authorization": f"Bearer {raw_jwt}"},
                json={"category": category, "value": value, "is_active": True},
                timeout=self._timeout,
            )
            if resp.status_code in {200, 201}:
                # If user explicitly disliked a cuisine, deactivate any matching preferred_cuisine row.
                if category == "disliked_item" and value.get("kind") == "cuisine" and value.get("item"):
                    target = str(value["item"]).strip().lower()
                    existing = await self._http.get(
                        f"{self._base_url}/api/preferences",
                        headers={"Authorization": f"Bearer {raw_jwt}"},
                        params={"category": "preferred_cuisine", "limit": 20},
                        timeout=self._timeout,
                    )
                    if existing.status_code == 200:
                        for row in existing.json().get("preferences") or []:
                            cval = str((row.get("value") or {}).get("cuisine", "")).strip().lower()
                            if cval == target and row.get("id"):
                                await self._http.patch(
                                    f"{self._base_url}/api/preferences/{row['id']}",
                                    headers={"Authorization": f"Bearer {raw_jwt}"},
                                    json={"is_active": False},
                                    timeout=self._timeout,
                                )
                return True, "saved"
            return False, f"HTTP_{resp.status_code}"
        except httpx.RequestError as exc:
            logger.warning(
                "preference_save_failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return False, type(exc).__name__

    async def clear(
        self,
        *,
        raw_jwt: str,
        scope: Literal["learned", "all"] = "all",
        category: str | None = None,
    ) -> tuple[bool, int]:
        params: dict[str, str] = {"scope": scope}
        if category:
            params["category"] = category
        try:
            resp = await self._http.delete(
                f"{self._base_url}/api/preferences",
                headers={"Authorization": f"Bearer {raw_jwt}"},
                params=params,
                timeout=self._timeout,
            )
            if resp.status_code == 200:
                return True, int(resp.json().get("deleted_count", 0))
            return False, 0
        except (httpx.RequestError, ValueError) as exc:
            logger.warning(
                "preference_clear_failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return False, 0
