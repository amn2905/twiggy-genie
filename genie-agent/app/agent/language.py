"""Script- and cue-aware language detection for English, Hindi (Devanagari), and Hinglish."""

from __future__ import annotations

import re
from typing import Literal

LanguageMode = Literal["auto", "en", "hi", "hinglish"]
DetectedLanguage = Literal["en", "hi", "hinglish"]

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
# Lightweight Roman-Hindi discourse markers used ONLY as soft signals alongside LLM semantics.
_HINGLISH_MARKERS = frozenset(
    {
        "yaar",
        "mujhe",
        "mujhko",
        "kuch",
        "khana",
        "khane",
        "khate",
        "chahiye",
        "karo",
        "dikhana",
        "dikhao",
        "batao",
        "teekha",
        "chatpata",
        "nahi",
        "nahin",
        "bilkul",
        "zyada",
        "hona",
        "hai",
        "hain",
        "isko",
        "iska",
        "yehi",
        "yahi",
        "theek",
        "haan",
        "accha",
        "achha",
        "achhe",
        "aaj",
        "mann",
        "thoda",
        "mein",
        "se",
        "ka",
        "ki",
        "ke",
        "kar",
        "do",
        "bahut",
        "koi",
        "mera",
        "mere",
        "abhi",
        "kal",
        "wala",
        "wale",
        "hata",
        "hatao",
        "bhai",
    }
)


def detect_message_language(message: str) -> DetectedLanguage:
    """Detect whether text is primarily English, Devanagari Hindi, or Roman Hinglish."""
    text = message.strip()
    if not text:
        return "en"
    dev_chars = len(_DEVANAGARI_RE.findall(text))
    if dev_chars >= 2:
        return "hi"
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "en"
    hits = sum(1 for tok in tokens if tok in _HINGLISH_MARKERS)
    if hits >= 2 or (hits >= 1 and len(tokens) <= 6):
        return "hinglish"
    return "en"


def resolve_response_language(
    message: str,
    *,
    preferred: LanguageMode = "auto",
    previous_detected: DetectedLanguage | None = None,
) -> DetectedLanguage:
    """Honor explicit user preference; in 'auto' mode mirror the latest message naturally."""
    if preferred in {"en", "hi", "hinglish"}:
        return preferred
    detected = detect_message_language(message)
    if detected == "en" and previous_detected in {"hi", "hinglish"} and len(message.strip().split()) <= 2:
        return previous_detected
    return detected
