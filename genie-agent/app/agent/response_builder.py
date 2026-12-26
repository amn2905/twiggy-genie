"""Authoritative structured response & natural speech builder for Genie turns.

Derives `structured_data`, `suggested_actions`, and `speech_text` strictly from
verified MCP tool payloads and backend state — never invents prices, diets,
allergens, availability, or order confirmation status from untrusted LLM text.
"""

from __future__ import annotations

import re
from typing import Any

from app.agent.language import DetectedLanguage
from app.agent.safety import strip_sensitive_fields
from app.conversations.schemas import (
    GenieStructuredResponse,
    ResponseType,
    StructuredCart,
    StructuredCartItem,
    StructuredDish,
    StructuredOrder,
    StructuredRestaurant,
    SuggestedAction,
)
from app.observability.logging import scrub_text

_INTERNAL_ID_PAREN_RE = re.compile(
    r"\(\s*(?:(?:dish|restaurant|item|order|confirmation|ref(?:erence)?)\s*(?:id)?\s*[:#]?\s*)?"
    r"(?:[RD]\d{3,6}|ref[_-][A-Za-z0-9]+|tg_[a-z]+_[A-Za-z0-9_\-]+|[0-9a-f]{8}-[0-9a-f\-]{27})\s*\)",
    re.IGNORECASE,
)
_INLINE_CATALOG_ID_RE = re.compile(r"\b(?:dish|restaurant)\s+id\s*[:#]?\s*[RD]\d{3,6}\b", re.IGNORECASE)
_CODE_ID_RE = re.compile(r"`[^`]*(?:[RD]\d{3,6}|tg_[a-z]+_|ref[_-])[^`]*`", re.IGNORECASE)
_MD_TABLE_SEP_RE = re.compile(r"\|(?:\s*:?-+:?\s*\|)+")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_RAW_JSON_BLOCK_RE = re.compile(r"```[\s\S]*?```")
_BOLD_ITALIC_RE = re.compile(r"[`*_#>~]+")


def spice_label(level: int | None) -> str | None:
    if level is None:
        return None
    if level <= 1:
        return "very mild"
    if level == 2:
        return "mild"
    if level == 3:
        return "medium spice"
    if level == 4:
        return "spicy"
    return "extra spicy"


def allergen_phrase(allergens: list[str] | None, *, lang: DetectedLanguage = "en") -> str:
    """Strictly conservative allergen wording — never says 'allergen-free'."""
    if allergens is None:
        if lang == "hi":
            return "एलर्जन जानकारी उपलब्ध नहीं है।"
        if lang == "hinglish":
            return "Allergen information unavailable hai."
        return "Allergen information is unavailable."
    clean = [str(a).strip() for a in allergens if str(a).strip()]
    if not clean:
        if lang == "hi":
            return "रेस्टोरेंट द्वारा कोई एलर्जन सूचीबद्ध नहीं है।"
        if lang == "hinglish":
            return "Restaurant ne koi allergen list nahi kiya hai."
        return "No allergens listed by the restaurant."
    joined = ", ".join(clean)
    if lang == "hi":
        return f"इसमें {joined} शामिल है।"
    if lang == "hinglish":
        return f"Isme {joined} hai."
    return f"Contains {joined}."


def _safe_str(val: Any, *, max_len: int = 240) -> str:
    if val is None:
        return ""
    return scrub_text(str(val)).strip()[:max_len]


def _safe_restaurant(raw: dict[str, Any]) -> StructuredRestaurant:
    rating_val = raw.get("rating")
    try:
        rating_f = float(rating_val) if rating_val is not None else None
    except (TypeError, ValueError):
        rating_f = None
    eta_val = raw.get("estimated_eta_minutes")
    try:
        eta_i = int(eta_val) if eta_val is not None else None
    except (TypeError, ValueError):
        eta_i = None
    pb_val = raw.get("price_band")
    try:
        pb_i = int(pb_val) if pb_val is not None else None
    except (TypeError, ValueError):
        pb_i = None
    desc = raw.get("untrusted_description") or raw.get("description")
    return StructuredRestaurant(
        id=_safe_str(raw.get("id"), max_len=64),
        name=_safe_str(raw.get("name"), max_len=160),
        cuisine=_safe_str(raw.get("cuisine"), max_len=80),
        city=_safe_str(raw.get("city"), max_len=80) or None,
        rating=rating_f,
        is_open=bool(raw.get("is_open")) if raw.get("is_open") is not None else None,
        price_band=pb_i,
        estimated_eta_minutes=eta_i,
        description=_safe_str(desc, max_len=240) or None,
    )


def _safe_dish(
    raw: dict[str, Any], *, restaurant_id: str | None = None, restaurant_name: str | None = None
) -> StructuredDish:
    allergens_raw = raw.get("allergens")
    if allergens_raw is None:
        allergens: list[str] | None = None
    elif isinstance(allergens_raw, list):
        allergens = [_safe_str(a, max_len=40) for a in allergens_raw if _safe_str(a, max_len=40)]
    else:
        allergens = None

    def _opt_int(val: Any) -> int | None:
        try:
            return int(val) if val is not None else None
        except (TypeError, ValueError):
            return None

    def _opt_float(val: Any) -> float | None:
        try:
            return float(val) if val is not None else None
        except (TypeError, ValueError):
            return None

    raw_veg = raw.get("veg_type")
    veg_type = str(raw_veg).lower() if raw_veg in {"veg", "egg", "nonveg"} else None
    raw_jain = raw.get("jain_friendly")
    jain_friendly = raw_jain if isinstance(raw_jain, bool) else None
    raw_avail = raw.get("is_available")
    is_available = raw_avail if isinstance(raw_avail, bool) else None
    ingredients_raw = raw.get("ingredients")
    ingredients = (
        [_safe_str(x, max_len=60) for x in ingredients_raw[:15] if _safe_str(x, max_len=60)]
        if isinstance(ingredients_raw, list)
        else None
    )

    return StructuredDish(
        id=_safe_str(raw.get("id") or raw.get("dish_id"), max_len=64),
        restaurant_id=_safe_str(raw.get("restaurant_id") or restaurant_id, max_len=64) or None,
        restaurant_name=_safe_str(raw.get("restaurant_name") or restaurant_name, max_len=160) or None,
        name=_safe_str(raw.get("name") or raw.get("dish_name"), max_len=160),
        price_inr=_opt_int(raw.get("price_inr") if "price_inr" in raw else raw.get("price")),
        veg_type=veg_type,  # type: ignore[arg-type]
        jain_friendly=jain_friendly,
        spice_level=_opt_int(raw.get("spice_level")),
        allergens=allergens,
        prep_minutes=_opt_int(raw.get("prep_minutes")),
        rating=_opt_float(raw.get("rating")),
        is_available=is_available,
        ingredients=ingredients,
    )


def _safe_cart(raw: dict[str, Any]) -> StructuredCart:
    rest_raw = raw.get("restaurant")
    rest_name = _safe_str(rest_raw.get("name"), max_len=160) if isinstance(rest_raw, dict) else None
    rest_id = _safe_str(rest_raw.get("id"), max_len=64) if isinstance(rest_raw, dict) else None
    items: list[StructuredCartItem] = []
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        allergens_raw = it.get("allergens")
        allergens = (
            [_safe_str(a, max_len=40) for a in allergens_raw if _safe_str(a, max_len=40)]
            if isinstance(allergens_raw, list)
            else None
        )
        items.append(
            StructuredCartItem(
                cart_item_id=_safe_str(it.get("cart_item_id") or it.get("id"), max_len=80),
                dish_id=_safe_str(it.get("dish_id"), max_len=64),
                dish_name=_safe_str(it.get("dish_name"), max_len=160),
                quantity=int(it.get("quantity") or 1),
                unit_price_inr=int(it.get("unit_price_inr") or it.get("unit_price") or 0),
                line_total_inr=int(
                    it.get("item_total_inr") or it.get("line_total") or it.get("line_total_inr") or 0
                ),
                veg_type=it.get("veg_type") if it.get("veg_type") in {"veg", "egg", "nonveg"} else None,
                jain_friendly=it.get("jain_friendly") if isinstance(it.get("jain_friendly"), bool) else None,
                allergens=allergens,
                is_available=it.get("is_available") if isinstance(it.get("is_available"), bool) else None,
            )
        )
    pricing = raw.get("pricing") if isinstance(raw.get("pricing"), dict) else {}
    return StructuredCart(
        restaurant_id=rest_id or None,
        restaurant_name=rest_name or None,
        items=items,
        subtotal_inr=int(raw.get("subtotal_inr") or pricing.get("subtotal") or 0),
        delivery_fee_inr=int(raw.get("delivery_fee_inr") or pricing.get("delivery_fee") or 0),
        service_fee_inr=int(raw.get("service_fee_inr") or pricing.get("service_fee") or 0),
        final_total_inr=int(raw.get("final_total_inr") or pricing.get("total_amount") or 0),
        estimated_eta_minutes=(
            int(raw["estimated_eta_minutes"]) if raw.get("estimated_eta_minutes") is not None else None
        ),
        saved_default_budget_inr=(
            int(raw["saved_default_budget_inr"])
            if raw.get("saved_default_budget_inr") is not None
            else None
        ),
        requires_budget_override=bool(raw.get("requires_budget_override")),
        requires_high_value_confirm=bool(raw.get("requires_high_value_confirm")),
    )


def _safe_order(raw: dict[str, Any]) -> StructuredOrder:
    return StructuredOrder(
        order_id=_safe_str(raw.get("order_id") or raw.get("id"), max_len=80) or None,
        order_number=_safe_str(raw.get("order_number"), max_len=64) or None,
        restaurant_name=_safe_str(raw.get("restaurant_name"), max_len=160) or None,
        status=_safe_str(raw.get("current_status") or raw.get("status"), max_len=40) or None,
        total_inr=(
            int(raw.get("total_payable_inr") or raw.get("total_amount") or raw.get("total_inr"))
            if any(raw.get(k) is not None for k in ("total_payable_inr", "total_amount", "total_inr"))
            else None
        ),
        eta_minutes=int(raw["eta_minutes"]) if raw.get("eta_minutes") is not None else None,
        delivery_address=_safe_str(raw.get("delivery_address"), max_len=240) or None,
    )


def _clean_prose_for_speech(text: str, *, lang: DetectedLanguage = "en", max_chars: int = 380) -> str:
    """Convert customer-facing Markdown text into clean, concise spoken text without IDs or tables."""
    t = scrub_text(text)
    t = _RAW_JSON_BLOCK_RE.sub(" ", t)
    t = _MD_TABLE_SEP_RE.sub(" ", t)
    # Remove markdown table lines so TTS never reads pipes.
    non_table_lines = [
        line for line in t.splitlines() if not (line.strip().startswith("|") and line.count("|") >= 2)
    ]
    t = " ".join(non_table_lines)
    t = _INTERNAL_ID_PAREN_RE.sub("", t)
    t = _INLINE_CATALOG_ID_RE.sub("", t)
    t = _CODE_ID_RE.sub("", t)
    t = _MD_LINK_RE.sub(r"\1", t)
    t = _BOLD_ITALIC_RE.sub("", t)
    t = re.sub(r"[|•]+", ", ", t)
    rupee_word = "रुपये" if lang == "hi" else "rupees"
    t = re.sub(r"₹\s*(\d+(?:,\d+)*(?:\.\d+)?)", rf"\1 {rupee_word}", t)
    t = re.sub(r"[⚠️✅❌🛒🍽️🎉✨]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= max_chars:
        return t
    clipped = t[:max_chars]
    last_punct = max(clipped.rfind("."), clipped.rfind("?"), clipped.rfind("!"), clipped.rfind("।"))
    if last_punct >= int(max_chars * 0.45):
        return clipped[: last_punct + 1].strip()
    last_space = clipped.rfind(" ")
    return (clipped[:last_space] if last_space > 40 else clipped).strip() + "."


def _dish_speech_summary(
    dish: StructuredDish, *, lang: DetectedLanguage, include_prompt: bool = True
) -> str:
    where = f" at {dish.restaurant_name}" if dish.restaurant_name else ""
    price_part = (
        f" for {dish.price_inr} रुपये"
        if (dish.price_inr is not None and lang == "hi")
        else f" for {dish.price_inr} rupees"
        if dish.price_inr is not None
        else ""
    )
    traits: list[str] = []
    if dish.veg_type == "veg":
        traits.append("vegetarian")
    elif dish.veg_type == "egg":
        traits.append("eggetarian")
    elif dish.veg_type == "nonveg":
        traits.append("non-vegetarian")
    if dish.jain_friendly is True:
        traits.append("Jain-friendly")
    sp = spice_label(dish.spice_level)
    if sp:
        traits.append(sp)

    if lang == "hi":
        parts = [f"{dish.name}{price_part} उपलब्ध है।" if dish.is_available is not False else f"{dish.name} अभी उपलब्ध नहीं है।"]
        if dish.prep_minutes is not None and dish.is_available is not False:
            parts.append(f"इसे तैयार होने में लगभग {dish.prep_minutes} मिनट लगते हैं।")
        if include_prompt and dish.is_available is not False:
            parts.append("क्या मैं इसे आपके कार्ट में जोड़ दूँ?")
        return " ".join(parts)

    if lang == "hinglish":
        if dish.is_available is False:
            return f"{dish.name}{where} abhi available nahi hai. Kya main similar options dikhaun?"
        trait_str = f" Yeh {', '.join(traits)} hai." if traits else ""
        prep_str = f" Ready hone mein lagbhag {dish.prep_minutes} minutes lagenge." if dish.prep_minutes is not None else ""
        ask = " Kya main ise cart mein add kar doon?" if include_prompt else ""
        return f"{dish.name}{where}{price_part} available hai.{trait_str}{prep_str}{ask}"

    if dish.is_available is False:
        return f"{dish.name}{where} is currently unavailable. Would you like similar options?"
    trait_str = f" It's {', '.join(traits)}." if traits else ""
    prep_str = f" It takes about {dish.prep_minutes} minutes to prepare." if dish.prep_minutes is not None else ""
    ask = " Would you like me to add it to your cart?" if include_prompt else ""
    return f"{dish.name}{where} is available{price_part}.{trait_str}{prep_str}{ask}"


def _pick_focused_dish(dishes: list[StructuredDish], user_message: str) -> StructuredDish | None:
    if len(dishes) == 1:
        return dishes[0]
    low = user_message.lower()
    for d in dishes:
        if d.name and len(d.name) >= 3 and d.name.lower() in low:
            return d
    return None


def build_structured_response(
    *,
    message: str,
    user_message: str,
    response_language: DetectedLanguage,
    tool_results: list[tuple[str, dict[str, Any]]],
    conversation_state: str,
    explicit_type: ResponseType | None = None,
) -> GenieStructuredResponse:
    """Build customer-facing structured response + concise speech_text from real MCP outputs."""
    clean_msg = scrub_text(message)
    structured_data: dict[str, Any] = {}
    actions: list[SuggestedAction] = []
    response_type: ResponseType = explicit_type or "text"
    speech_text = ""

    # Inspect authoritative tool outputs from latest relevant tool backwards.
    last_by_tool: dict[str, dict[str, Any]] = {}
    for tool_name, payload in tool_results:
        if isinstance(payload, dict) and "error" not in payload:
            last_by_tool[tool_name] = strip_sensitive_fields(payload)

    if explicit_type == "order_placed" or "place_order" in last_by_tool:
        raw = last_by_tool.get("place_order", {})
        if raw:
            order = _safe_order(raw)
            response_type = "order_placed"
            structured_data = {"order": order.model_dump()}
            if order.order_id:
                actions.append(
                    SuggestedAction(label="View Order Details", action_type="navigate_order", payload={"order_id": order.order_id})
                )
            actions.append(
                SuggestedAction(label="Refresh Status", action_type="send_message", payload={"message": f"track my order"})
            )
            amt = f" for {order.total_inr} rupees" if order.total_inr is not None else ""
            eta = f" It should arrive in about {order.eta_minutes} minutes." if order.eta_minutes is not None else ""
            where = f" from {order.restaurant_name}" if order.restaurant_name else ""
            if response_language == "hi":
                speech_text = f"आपका ऑर्डर{where} सफलतापूर्वक प्लेस हो गया है।"
            elif response_language == "hinglish":
                speech_text = f"Aapka order{where} place ho gaya hai{amt}.{eta}"
            else:
                speech_text = f"Your order{where} has been placed{amt}.{eta}"
        else:
            response_type = "order_placed"
            speech_text = _clean_prose_for_speech(clean_msg, lang=response_language)

    elif explicit_type == "order_cancelled" or "cancel_order" in last_by_tool:
        raw = last_by_tool.get("cancel_order", {})
        response_type = "order_cancelled"
        if raw:
            order = _safe_order(raw)
            structured_data = {"order": order.model_dump()}
            if order.order_id:
                actions.append(
                    SuggestedAction(label="View Order Details", action_type="navigate_order", payload={"order_id": order.order_id})
                )
        speech_text = _clean_prose_for_speech(clean_msg, lang=response_language)

    elif explicit_type == "order_preview" or conversation_state in {
        "AWAITING_BUDGET_APPROVAL",
        "AWAITING_HIGH_VALUE_APPROVAL",
        "AWAITING_ORDER_CONFIRMATION",
    }:
        response_type = "order_preview"
        prev = last_by_tool.get("preview_order")
        if prev:
            total = prev.get("final_total_inr")
            rname = _safe_str(prev.get("restaurant_name"), max_len=120)
            where = f" from {rname}" if rname else ""
            if conversation_state == "AWAITING_BUDGET_APPROVAL":
                budget = prev.get("saved_default_budget_inr")
                if response_language == "hinglish":
                    speech_text = f"Order preview ready hai{where}, total {total} rupees hai jo aapke {budget} rupees budget se zyada hai. Kya aap ek baar ke liye budget override approve karte hain?"
                elif response_language == "hi":
                    speech_text = f"आपका ऑर्डर प्रिव्यू तैयार है। कुल राशि {total} रुपये है जो आपके बजट से अधिक है। कृपया बजट ओवरराइड को स्पष्ट रूप से मंज़ूर करें या रद्द करें।"
                else:
                    speech_text = f"Your order preview{where} totals {total} rupees, which exceeds your saved budget of {budget} rupees. Please confirm if you approve a one-time budget override, or cancel."
            elif conversation_state == "AWAITING_HIGH_VALUE_APPROVAL":
                if response_language == "hinglish":
                    speech_text = f"Yeh high-value order hai, total {total} rupees jo 2000 rupees se zyada hai. Please confirm karein ki aap is order ko approve karte hain ya cancel."
                elif response_language == "hi":
                    speech_text = f"इस ऑर्डर की कुल राशि {total} रुपये है, जो 2000 रुपये से अधिक है। कृपया आगे बढ़ने से पहले इसकी अलग से पुष्टि करें।"
                else:
                    speech_text = f"This order totals {total} rupees, which is over the 2000 rupee high-value limit. Please explicitly approve this high-value order, or cancel."
            else:
                if response_language == "hinglish":
                    speech_text = f"Aapka order preview{where} ready hai, total {total} rupees hai. Order place karne ke liye Confirm button dabayein ya cancel karein."
                elif response_language == "hi":
                    speech_text = f"आपका ऑर्डर प्रिव्यू तैयार है। कुल राशि {total} रुपये है। ऑर्डर प्लेस करने के लिए स्पष्ट रूप से पुष्टि करें या रद्द करें।"
                else:
                    speech_text = f"Your order preview{where} is ready for {total} rupees. Please confirm explicitly to place the order, or cancel."
        else:
            speech_text = _clean_prose_for_speech(clean_msg, lang=response_language)

    elif "track_order" in last_by_tool:
        order = _safe_order(last_by_tool["track_order"])
        response_type = "order_tracking"
        structured_data = {"order": order.model_dump()}
        if order.order_id:
            actions.append(
                SuggestedAction(label="View Order Details", action_type="navigate_order", payload={"order_id": order.order_id})
            )
        actions.append(
            SuggestedAction(label="Refresh Status", action_type="send_message", payload={"message": "refresh my order status"})
        )
        st = (order.status or "updated").replace("_", " ").lower()
        where = f" from {order.restaurant_name}" if order.restaurant_name else ""
        if response_language == "hinglish":
            speech_text = f"Aapka order{where} abhi {st} status par hai."
        elif response_language == "hi":
            speech_text = f"आपका ऑर्डर अभी {st} स्थिति में है।"
        else:
            speech_text = f"Your order{where} is currently {st}."

    elif "add_to_cart" in last_by_tool or "view_cart" in last_by_tool:
        raw_cart = last_by_tool.get("add_to_cart") or last_by_tool.get("view_cart") or {}
        cart = _safe_cart(raw_cart)
        response_type = "cart_summary"
        structured_data = {"cart": cart.model_dump()}
        if cart.items:
            actions.append(
                SuggestedAction(label="Preview Order", action_type="preview_order", payload={})
            )
        if cart.items and "add_to_cart" in last_by_tool:
            latest = cart.items[-1]
            if response_language == "hinglish":
                speech_text = f"{latest.dish_name} cart mein add ho gaya hai. Ab total {cart.final_total_inr} rupees hai. Order preview dekhna chahenge?"
            elif response_language == "hi":
                speech_text = f"{latest.dish_name} आपके कार्ट में जुड़ गया है। कुल राशि {cart.final_total_inr} रुपये है। क्या मैं ऑर्डर प्रिव्यू दिखाऊँ?"
            else:
                speech_text = f"Added {latest.dish_name} to your cart. Your total is now {cart.final_total_inr} rupees. Would you like to preview your order?"
        elif not cart.items:
            speech_text = (
                "Aapka cart abhi khaali hai."
                if response_language == "hinglish"
                else "आपका कार्ट अभी खाली है।"
                if response_language == "hi"
                else "Your cart is currently empty."
            )
        else:
            speech_text = (
                f"Aapke cart mein {len(cart.items)} item hain aur total {cart.final_total_inr} rupees hai."
                if response_language == "hinglish"
                else f"आपके कार्ट में {len(cart.items)} आइटम हैं, कुल राशि {cart.final_total_inr} रुपये है।"
                if response_language == "hi"
                else f"Your cart has {len(cart.items)} item{'s' if len(cart.items) != 1 else ''}, totaling {cart.final_total_inr} rupees."
            )

    elif "get_menu" in last_by_tool:
        raw_menu = last_by_tool["get_menu"]
        rest_raw = raw_menu.get("restaurant") if isinstance(raw_menu.get("restaurant"), dict) else {}
        rest = _safe_restaurant(rest_raw) if rest_raw else None
        dishes = [
            _safe_dish(d, restaurant_id=rest.id if rest else None, restaurant_name=rest.name if rest else None)
            for d in (raw_menu.get("dishes") or [])
            if isinstance(d, dict) and d.get("name")
        ]
        focused = _pick_focused_dish(dishes, user_message)
        if focused is not None:
            others = [d for d in dishes if d.id != focused.id][:6]
            response_type = "dish_detail"
            structured_data = {
                "restaurant": rest.model_dump() if rest else None,
                "dish": focused.model_dump(),
                "similar_dishes": [d.model_dump() for d in others],
            }
            if focused.is_available is not False:
                actions.append(
                    SuggestedAction(
                        label="Add to Cart",
                        action_type="add_to_cart",
                        payload={"dish_id": focused.id, "dish_name": focused.name, "quantity": 1},
                    )
                )
            if rest and rest.id:
                actions.append(
                    SuggestedAction(
                        label="View Full Menu",
                        action_type="navigate_restaurant",
                        payload={"restaurant_id": rest.id},
                    )
                )
            actions.append(
                SuggestedAction(
                    label="Find Similar Dishes",
                    action_type="send_message",
                    payload={"message": f"Find dishes similar to {focused.name}"},
                )
            )
            speech_text = _dish_speech_summary(focused, lang=response_language)
        else:
            response_type = "menu"
            structured_data = {
                "restaurant": rest.model_dump() if rest else None,
                "dishes": [d.model_dump() for d in dishes[:12]],
                "total_dishes": int(raw_menu.get("total_dishes", len(dishes))),
            }
            if rest and rest.id:
                actions.append(
                    SuggestedAction(
                        label="View Full Menu",
                        action_type="navigate_restaurant",
                        payload={"restaurant_id": rest.id},
                    )
                )
            rname = rest.name if rest else "this restaurant"
            cnt = len(dishes)
            if cnt == 0:
                speech_text = (
                    f"{rname} par aapke filters ke hisaab se koi dish nahi mili."
                    if response_language == "hinglish"
                    else f"{rname} पर आपके फ़िल्टर के अनुसार कोई डिश नहीं मिली।"
                    if response_language == "hi"
                    else f"I didn't find any dishes matching your preferences at {rname}."
                )
            elif response_language == "hinglish":
                speech_text = f"Mujhe {rname} mil gaya hai. Yahan {cnt} matching dishes hain. Kisi bhi dish ko add karne ke liye bata sakte hain."
            elif response_language == "hi":
                speech_text = f"मुझे {rname} का मेन्यू मिल गया है। यहाँ {cnt} उपलब्ध डिश दिखाई जा रही हैं।"
            else:
                speech_text = f"I found {rname}. Here are {cnt} matching dishes from the menu. Tell me which one you'd like to add."

    elif "search_restaurants" in last_by_tool:
        raw_sr = last_by_tool["search_restaurants"]
        rests = [
            _safe_restaurant(r)
            for r in (raw_sr.get("restaurants") or [])
            if isinstance(r, dict) and r.get("name")
        ][:8]
        response_type = "restaurant_list"
        structured_data = {
            "restaurants": [r.model_dump() for r in rests],
            "total_matches": int(raw_sr.get("total_matches", len(rests))),
        }
        top_names = ", ".join(r.name for r in rests[:3])
        if not rests:
            speech_text = (
                "Aapke preferences ke hisaab se abhi koi matching restaurant nahi mila."
                if response_language == "hinglish"
                else "आपकी पसंद के अनुसार अभी कोई रेस्टोरेंट नहीं मिला।"
                if response_language == "hi"
                else "I couldn't find any matching open restaurants for those preferences."
            )
        elif response_language == "hinglish":
            speech_text = f"Mujhe {len(rests)} matching restaurants mile hain, jaise {top_names}. Kiska menu dekhna chahenge?"
        elif response_language == "hi":
            speech_text = f"मुझे {len(rests)} उपयुक्त रेस्टोरेंट मिले हैं, जिनमें {top_names} शामिल हैं। आप किसका मेन्यू देखना चाहेंगे?"
        else:
            speech_text = f"I found {len(rests)} matching restaurants, including {top_names}. Which menu would you like to browse?"

    else:
        speech_text = _clean_prose_for_speech(clean_msg, lang=response_language)

    return GenieStructuredResponse(
        response_type=response_type,
        message=clean_msg,
        speech_text=speech_text or _clean_prose_for_speech(clean_msg, lang=response_language),
        response_language=response_language,
        structured_data=structured_data,
        suggested_actions=actions,
    )
