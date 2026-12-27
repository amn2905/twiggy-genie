"""Structured Pydantic natural-language intent extraction."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

IntentAction = Literal[
    "order",
    "search",
    "menu",
    "quantity_set",
    "quantity_increment",
    "remove_last",
    "clear_cart",
    "replace_item",
    "view_cart",
    "preview",
    "place_order",
    "track",
    "cancel",
    "ambiguous",
    "general",
]

_CUISINES = (
    "south indian",
    "north indian",
    "chinese",
    "biryani",
    "street food",
    "healthy",
    "desserts",
    "seafood",
)

_ALLERGEN_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bpeanuts?\b|\bgroundnuts?\b", "peanut"),
    (r"\btree\s*nuts?\b|\bnuts?\b", "tree_nut"),
    (r"\bdairy\b|\bmilk\b|\blactose\b", "dairy"),
    (r"\bgluten\b|\bwheat\b", "gluten"),
    (r"\bsoy(?:a|beans?)?\b", "soy"),
    (r"\bshell\s*fish\b|\bprawns?\b|\bshrimp\b", "shellfish"),
    (r"\beggs?\b", "egg"),
)

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class ParsedIntent(BaseModel):
    action: IntentAction = "general"
    diet: str | None = None
    allergens: list[str] = Field(default_factory=list)
    max_budget_inr: int | None = None
    max_eta_minutes: int | None = None
    cuisine: str | None = None
    spice_preference: Literal["mild", "medium", "spicy"] | None = None
    quantity: int | None = None
    restaurant_query: str | None = None
    dish_query: str | None = None
    diet_conflict: bool = False


def parse_intent(message: str, *, saved_diet: str | None = None) -> ParsedIntent:
    text = message.strip()
    low = text.lower()
    intent = ParsedIntent()

    # Budget extraction (e.g., "under ₹300", "below 250", "under rs 400", "budget of 350", "300 ke andar")
    m_budget = re.search(
        r"(?:under|below|max(?:imum)?|at\s+most|less\s+than|up\s*to|no(?:t)?\s+more\s+than|within|budget(?:\s+(?:of|is|cap))?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})(?!\s*(?:min(?:ute)?s?|hrs?|hours?|km|g|kg|ml|items?|dishes?|people|persons?)\b)",
        low,
    )
    if not m_budget:
        m_budget = re.search(
            r"(?:₹|rs\.?|inr)?\s*(\d{2,5})\s*(?:ke\s+andar|tak|se\s+kam)\b",
            low,
        )
    if m_budget:
        intent.max_budget_inr = int(m_budget.group(1))

    # ETA extraction (e.g., "within 30 minutes", "in 25 mins")
    m_eta = re.search(r"(?:in|within|under|arrives?\s+in)\s*(\d{1,3})\s*(?:min(?:ute)?s?)\b", low)
    if m_eta:
        intent.max_eta_minutes = int(m_eta.group(1))

    # Diet extraction
    if re.search(r"\bjain\b", low):
        intent.diet = "jain"
    elif re.search(r"\beggetarian\b|\begg-?friendly\b", low):
        intent.diet = "eggetarian"
    elif re.search(r"\bnon-?veg\b|\bchicken\b|\bmutton\b|\bfish\b|\bprawn", low):
        intent.diet = "nonveg"
    elif re.search(r"\bvegetarian\b|\bveg\b", low):
        intent.diet = "veg"

    if saved_diet and intent.diet:
        if saved_diet == "veg" and intent.diet == "nonveg":
            intent.diet_conflict = True
        elif saved_diet == "jain" and intent.diet in {"veg", "eggetarian", "nonveg"}:
            intent.diet_conflict = intent.diet != "veg"
        elif saved_diet == "eggetarian" and intent.diet == "nonveg":
            intent.diet_conflict = True

    # Excluded allergens
    if re.search(r"\b(no|without|allergic to|avoid|free)\b", low):
        for pat, canonical in _ALLERGEN_PATTERNS:
            if re.search(pat, low) and canonical not in intent.allergens:
                intent.allergens.append(canonical)

    # Cuisine
    for c in _CUISINES:
        if c in low:
            intent.cuisine = c.title()
            break

    # Spice preference
    if re.search(r"\bless spicy\b|\bmild\b|\bnot spicy\b|\blight\b", low):
        intent.spice_preference = "mild"
    elif re.search(r"\bspicy\b|\bhot\b|\bfiery\b", low):
        intent.spice_preference = "spicy"
    elif re.search(r"\bmedium spice\b|\bmoderately spicy\b", low):
        intent.spice_preference = "medium"

    # Control actions
    if re.search(r"\b(clear|empty)\s+(my\s+)?cart\b", low):
        intent.action = "clear_cart"
        return intent

    if re.search(r"\bremove\s+(the\s+)?last(\s+item)?\b|\bdelete\s+(the\s+)?last(\s+item)?\b", low):
        intent.action = "remove_last"
        return intent

    if re.search(r"\badd\s+one\s+more\b|\bone\s+more\b|\banother\s+one\b", low):
        intent.action = "quantity_increment"
        intent.quantity = 1
        return intent

    m_make = re.search(r"\bmake\s+(?:it|that)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", low)
    if m_make:
        raw_q = m_make.group(1)
        intent.action = "quantity_set"
        intent.quantity = int(raw_q) if raw_q.isdigit() else _WORD_NUMBERS[raw_q]
        return intent

    if re.search(r"\breplace\b|\bswap\b|\bchange\s+(?:it|this)\s+to\b", low):
        intent.action = "replace_item"
        return intent

    if re.search(r"\b(show|view|check|see)\s+(me\s+)?(my\s+)?cart\b", low):
        intent.action = "view_cart"
        return intent

    if re.search(r"\bpreview\s+(my\s+)?order\b|\bcheckout\b", low):
        intent.action = "preview"
        return intent

    if re.search(r"\bplace\s+(my\s+|the\s+)?order\b", low):
        intent.action = "place_order"
        return intent

    if re.search(r"\btrack\s+(my\s+|the\s+)?order\b|\border\s+status\b", low):
        intent.action = "track"
        return intent

    if re.search(r"\bcancel\s+(my\s+|the\s+)?order\b", low):
        intent.action = "cancel"
        return intent

    # Ambiguous vague requests
    if re.fullmatch(r"(?:order\s+|get\s+me\s+)?(?:something|anything)\s+(?:good|nice|tasty|yummy|food)?[.!?]*", low):
        intent.action = "ambiguous"
        return intent

    # Restaurant lookup hint
    m_rest = re.search(r"\bfrom\s+([a-z0-9 '&-]{3,40})", low)
    if m_rest:
        intent.restaurant_query = m_rest.group(1).strip(" .,!?")

    if re.search(r"\bmenu\b", low):
        intent.action = "menu"
    elif re.search(r"\b(find|search|show|suggest|recommend|restaurants?|options?)\b", low):
        intent.action = "search"
    elif re.search(r"\b(order|add|want|get me|i'd like|buy)\b", low):
        intent.action = "order"
        m_dish = re.search(
            r"\b(?:order|add|get\s+me|i'd\s+like|buy)\s+(?:a\s+|an\s+|some\s+)?([a-z][a-z0-9\s'-]{2,40}?)(?:\s+for\s+me|\s+from\s+|\s+under\s+|\s+below\s+|\s+within\s+|[.!?]|$)",
            low,
        )
        if m_dish:
            candidate = m_dish.group(1).strip()
            if candidate not in {"food", "something", "anything", "meal", "dinner", "lunch", "breakfast"}:
                intent.dish_query = candidate

    return intent
