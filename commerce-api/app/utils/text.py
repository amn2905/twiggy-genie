"""Text and allergen normalization helpers.

Treats all external dataset strings (e.g., restaurant descriptions) strictly as
untrusted plain data. Never executes or interprets embedded instructions.
"""

from __future__ import annotations

import re

# Removes C0 control characters (except newline/tab) and DEL.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Canonical allergen aliases mapped to dataset tokens (`dairy`, `egg`, `gluten`,
# `peanut`, `shellfish`, `soy`, `tree_nut`). Unknown values are normalized cleanly
# (lowercase + underscore) rather than dropped.
_ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "milk": "dairy",
    "lactose": "dairy",
    "eggs": "egg",
    "wheat": "gluten",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "shell fish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}


def sanitize_untrusted_text(value: str) -> str:
    """Strip unsafe control characters while preserving original display text."""
    return _CONTROL_CHARS_RE.sub("", value).strip()


def normalize_allergen_token(token: str) -> str:
    """Normalize a single allergen token to canonical lowercase form."""
    cleaned = re.sub(r"\s+", " ", token.strip().lower())
    if cleaned in _ALLERGEN_ALIASES:
        return _ALLERGEN_ALIASES[cleaned]
    return cleaned.replace(" ", "_")


def normalize_allergen_list(tokens: list[str] | None) -> list[str] | None:
    """Normalize a list of allergens while preserving None as unknown metadata."""
    if tokens is None:
        return None
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in tokens:
        if raw is None:
            continue
        token = normalize_allergen_token(str(raw))
        if token and token not in seen:
            seen.add(token)
            normalized.append(token)
    return normalized
