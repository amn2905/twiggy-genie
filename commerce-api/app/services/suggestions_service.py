"""Intelligent time-of-day and weather-aware recommendations (soft ranking over hard guardrails)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.models.catalog import Dish, Restaurant
from app.models.user import UserProfile
from app.services.catalog_service import to_restaurant_summary
from app.services.guardrails import check_allergen_safety, check_diet_compatibility
from app.services.weather_service import WeatherSnapshot, get_city_weather
from app.utils.eta import estimate_delivery_eta

MealPeriod = Literal["breakfast", "lunch", "evening_snacks", "dinner", "late_night"]

# Verified IANA timezone mapping for the 6 dataset cities (no fabricated global guesses).
_CITY_TIMEZONES: dict[str, str] = {
    "bengaluru": "Asia/Kolkata",
    "chennai": "Asia/Kolkata",
    "delhi": "Asia/Kolkata",
    "hyderabad": "Asia/Kolkata",
    "mumbai": "Asia/Kolkata",
    "pune": "Asia/Kolkata",
}

_MEAL_KEYWORDS: dict[MealPeriod, tuple[str, ...]] = {
    "breakfast": ("dosa", "idli", "poha", "upma", "paratha", "vada", "uttapam", "pongal", "chole"),
    "lunch": ("thali", "biryani", "rice", "dal", "paneer", "curry", "bowl", "salad", "pulao", "khichdi"),
    "evening_snacks": ("chaat", "samosa", "pakora", "momos", "noodles", "tikka", "roll", "bhel", "pav", "dosa", "fries"),
    "dinner": ("paneer", "biryani", "curry", "naan", "roti", "dal", "fried rice", "noodles", "manchurian", "korma"),
    "late_night": ("roll", "biryani", "fried rice", "noodles", "momos", "dosa", "soup", "maggi", "sandwich"),
}

_WEATHER_KEYWORDS: dict[str, tuple[str, ...]] = {
    "rain": ("soup", "pakora", "chaat", "samosa", "momos", "noodles", "biryani", "khichdi", "dal", "hot", "masala"),
    "cold": ("soup", "dal", "biryani", "paneer", "paratha", "khichdi", "korma", "curry", "noodles", "masala"),
    "hot": ("salad", "bowl", "raita", "lassi", "idli", "dosa", "healthy", "fruit", "ice", "kulfi", "shake"),
    "cloudy": ("chaat", "momos", "dosa", "paratha", "biryani", "noodles"),
}


def resolve_city_local_time(
    city: str | None, *, now_utc: datetime | None = None, default_timezone: str = "Asia/Kolkata"
) -> tuple[datetime, str]:
    tz_name = _CITY_TIMEZONES.get((city or "").strip().lower(), default_timezone)
    tz = ZoneInfo(tz_name)
    base = now_utc if now_utc is not None else datetime.now(tz)
    return base.astimezone(tz), tz_name


def determine_meal_period(local_dt: datetime) -> MealPeriod:
    hhmm = local_dt.hour * 60 + local_dt.minute
    if 300 <= hhmm < 660:        # 05:00 - 10:59
        return "breakfast"
    if 660 <= hhmm < 960:        # 11:00 - 15:59
        return "lunch"
    if 960 <= hhmm < 1170:       # 16:00 - 19:29
        return "evening_snacks"
    if 1170 <= hhmm < 1410:      # 19:30 - 23:29
        return "dinner"
    return "late_night"          # 23:30 - 04:59


def _meal_label(period: MealPeriod) -> str:
    return {
        "breakfast": "Breakfast",
        "lunch": "Lunch",
        "evening_snacks": "Evening snacks",
        "dinner": "Dinner",
        "late_night": "Late-night bites",
    }[period]


def build_contextual_suggestions(
    session: Session,
    profile: UserProfile,
    settings: Settings,
    *,
    max_budget: int | None = None,
    limit: int = 8,
    now_utc: datetime | None = None,
    weather_override: WeatherSnapshot | None = None,
    http_client: httpx.Client | None = None,
) -> dict:
    """Return real open restaurants & guardrail-verified dishes softly ranked by time + weather."""
    city = profile.city
    local_dt, tz_name = resolve_city_local_time(city, now_utc=now_utc, default_timezone=settings.default_timezone)
    meal_period = determine_meal_period(local_dt)
    weather = weather_override or get_city_weather(
        city,
        settings,
        user_lat=profile.lat,
        user_lng=profile.lng,
        http_client=http_client,
    )

    budget_cap = max_budget if max_budget is not None else profile.default_budget
    stmt = (
        select(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True))
    )
    if city and city.strip():
        stmt = stmt.where(Restaurant.city.ilike(city.strip()))
    restaurants = list(session.execute(stmt).unique().scalars().all())

    meal_kws = _MEAL_KEYWORDS[meal_period]
    weather_kws = _WEATHER_KEYWORDS.get(weather.condition, ()) if weather.available else ()

    scored_dishes: list[tuple[float, str, dict]] = []
    seen_restaurants: dict[str, dict] = {}

    for rest in restaurants:
        eta = estimate_delivery_eta(
            prep_minutes=15,
            restaurant_lat=rest.lat,
            restaurant_lng=rest.lng,
            user_lat=profile.lat,
            user_lng=profile.lng,
            user_city=city,
            avg_speed_kmh=settings.eta_avg_speed_kmh,
            fallback_travel_minutes=settings.eta_fallback_travel_minutes,
        )
        rest_summary = to_restaurant_summary(rest, eta=eta).model_dump(mode="json")

        for dish in rest.dishes:
            if not dish.is_available:
                continue
            if budget_cap is not None and dish.price > budget_cap:
                continue
            diet_ok, _dstat, _dmsg = check_diet_compatibility(profile.diet, dish)
            if not diet_ok:
                continue
            alg_ok, _astat, _amsg = check_allergen_safety(profile.allergens, dish)
            if not alg_ok:
                continue

            name_low = dish.name.lower()
            cuisine_low = rest.cuisine.lower()
            score = float(dish.rating) * 1.2 + float(rest.rating) * 0.5
            reasons: list[str] = []

            if any(kw in name_low for kw in meal_kws):
                score += 3.0
                reasons.append(f"Fits {_meal_label(meal_period).lower()}")
            elif meal_period == "evening_snacks" and ("street food" in cuisine_low or "chaat" in cuisine_low):
                score += 2.0
                reasons.append("Popular evening snack cuisine")
            elif meal_period == "breakfast" and "south indian" in cuisine_low:
                score += 2.0
                reasons.append("Great morning South Indian option")

            if weather.available and not weather.is_stale and weather_kws:
                if any(kw in name_low for kw in weather_kws):
                    score += 2.5
                    if weather.condition == "rain":
                        reasons.append("Warm comfort pick for rainy weather")
                    elif weather.condition == "hot":
                        reasons.append("Light option for warm weather")
                    elif weather.condition == "cold":
                        reasons.append("Warm pick for cooler weather")
                    else:
                        reasons.append(f"Good fit for {weather.condition} weather")

            if not reasons:
                reasons.append(f"Open now for {_meal_label(meal_period).lower()} matching your '{profile.diet}' profile")

            dish_eta = estimate_delivery_eta(
                prep_minutes=dish.prep_minutes,
                restaurant_lat=rest.lat,
                restaurant_lng=rest.lng,
                user_lat=profile.lat,
                user_lng=profile.lng,
                user_city=city,
                avg_speed_kmh=settings.eta_avg_speed_kmh,
                fallback_travel_minutes=settings.eta_fallback_travel_minutes,
            )
            scored_dishes.append(
                (
                    score,
                    dish.id,
                    {
                        "dish_id": dish.id,
                        "dish_name": dish.name,
                        "restaurant_id": rest.id,
                        "restaurant_name": rest.name,
                        "cuisine": rest.cuisine,
                        "price_inr": dish.price,
                        "rating": float(dish.rating),
                        "veg_type": dish.veg_type,
                        "jain_friendly": dish.jain_friendly,
                        "spice_level": dish.spice_level,
                        "allergens": list(dish.allergens) if isinstance(dish.allergens, list) else None,
                        "is_available": dish.is_available,
                        "eta_minutes": dish_eta.eta_minutes,
                        "reason": " · ".join(reasons),
                    },
                )
            )
            seen_restaurants.setdefault(rest.id, rest_summary)

    # Diversity: prefer at most 2 dishes per restaurant so users see breadth.
    scored_dishes.sort(key=lambda t: (-t[0], t[1]))
    picked: list[dict] = []
    per_rest_count: dict[str, int] = {}
    for _score, _did, item in scored_dishes:
        rid = item["restaurant_id"]
        if per_rest_count.get(rid, 0) >= 2:
            continue
        per_rest_count[rid] = per_rest_count.get(rid, 0) + 1
        picked.append(item)
        if len(picked) >= limit:
            break

    return {
        "city": city,
        "local_time": local_dt.isoformat(),
        "timezone": tz_name,
        "meal_period": meal_period,
        "meal_label": _meal_label(meal_period),
        "weather": {
            "available": weather.available,
            "condition": weather.condition,
            "temperature_c": weather.temperature_c,
            "precipitation_mm": weather.precipitation_mm,
            "cloud_cover_pct": weather.cloud_cover_pct,
            "observed_at": weather.observed_at,
            "source": weather.source,
            "is_stale": weather.is_stale,
            "attribution": weather.attribution,
            "reason": weather.reason,
        },
        "applied_diet": profile.diet,
        "applied_budget_inr": budget_cap,
        "restaurants": list(seen_restaurants.values())[:6],
        "dishes": picked,
        "note": "Suggestions are soft rankings over guardrail-verified open catalog items; nothing is added to your cart automatically.",
    }
