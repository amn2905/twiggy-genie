"""Single focused clarifying-question planner."""

from __future__ import annotations

from app.agent.intent_parser import ParsedIntent


def check_clarification_needed(
    intent: ParsedIntent,
    *,
    has_cart_items: bool,
    saved_default_budget: int | None,
) -> str | None:
    """Return exactly ONE clear question when essential info is ambiguous, else None."""
    if intent.action == "ambiguous":
        return "What kind of food would you prefer: North Indian, South Indian, Chinese, Biryani, or something else?"

    if intent.action in {"quantity_set", "quantity_increment", "remove_last", "replace_item"} and not has_cart_items:
        return "Your cart is currently empty—which dish would you like to add first?"

    # Never ask for a budget that is already saved on the user's profile.
    if intent.action == "order" and not intent.cuisine and not intent.dish_query and not intent.restaurant_query:
        if intent.max_budget_inr is None and saved_default_budget is None and not intent.diet and not intent.spice_preference:
            return "Which cuisine or dish are you in the mood for today?"

    return None
