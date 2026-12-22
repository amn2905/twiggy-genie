"""Metric 5: Honest verified LLM API cost calculation (returns None when unavailable)."""

from __future__ import annotations

from typing import Any


def compute_cost_summary(
    *,
    input_tokens_list: list[int | None],
    output_tokens_list: list[int | None],
    cached_input_tokens_list: list[int | None],
    input_price_per_1m: float | None,
    output_price_per_1m: float | None,
    cached_input_price_per_1m: float | None,
    successful_intents: int,
    currency: str = "USD",
) -> dict[str, Any]:
    valid_in = [t for t in input_tokens_list if t is not None]
    valid_out = [t for t in output_tokens_list if t is not None]
    valid_cached = [t for t in cached_input_tokens_list if t is not None]

    total_in = sum(valid_in) if valid_in else None
    total_out = sum(valid_out) if valid_out else None
    total_cached = sum(valid_cached) if valid_cached else None

    pricing_configured = input_price_per_1m is not None and output_price_per_1m is not None
    if total_in is None or total_out is None or not pricing_configured:
        reason = (
            "Provider token usage unavailable (no live LLM calls completed)."
            if total_in is None or total_out is None
            else "Pricing environment variables (GENIE_LLM_INPUT_PRICE_PER_1M / OUTPUT_PRICE_PER_1M) not configured."
        )
        return {
            "status": "unavailable",
            "reason": reason,
            "currency": currency,
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cached_input_tokens": total_cached,
            "total_estimated_cost": None,
            "average_cost_per_intent": None,
            "cost_per_successful_intent": None,
        }

    cached_cost = (
        ((total_cached or 0) / 1_000_000.0) * (cached_input_price_per_1m or 0.0)
        if cached_input_price_per_1m is not None
        else 0.0
    )
    billable_in = max(0, total_in - (total_cached or 0)) if cached_input_price_per_1m is not None else total_in
    total_cost = (
        (billable_in / 1_000_000.0) * input_price_per_1m
        + (total_out / 1_000_000.0) * output_price_per_1m
        + cached_cost
    )
    total_intents = len(input_tokens_list)
    return {
        "status": "verified",
        "reason": None,
        "currency": currency,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_cached_input_tokens": total_cached,
        "total_estimated_cost": round(total_cost, 6),
        "average_cost_per_intent": round(total_cost / total_intents, 6) if total_intents > 0 else None,
        "cost_per_successful_intent": (
            round(total_cost / successful_intents, 6) if successful_intents > 0 else None
        ),
    }
