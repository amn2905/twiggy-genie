"""Open-Meteo weather adapter with city-level TTL caching and honest stale/unavailable fallback.

Open-Meteo free tier (non-commercial use): no API key required, CC BY 4.0 attribution required.
Never fabricates coordinates—only queries verified DATASET_CITY_CENTROIDS (or explicit user coords).
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import Settings
from app.utils.eta import DATASET_CITY_CENTROIDS

logger = logging.getLogger(__name__)

WeatherCondition = Literal["rain", "hot", "cold", "cloudy", "comfortable", "unknown"]

OPEN_METEO_ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"

# WMO Weather interpretation codes used by Open-Meteo.
_RAIN_CODES = frozenset({51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99})
_CLOUDY_CODES = frozenset({2, 3, 45, 48})


@dataclass(frozen=True)
class WeatherSnapshot:
    available: bool
    city: str | None
    condition: WeatherCondition
    temperature_c: float | None
    precipitation_mm: float | None
    cloud_cover_pct: int | None
    weather_code: int | None
    observed_at: str | None
    source: Literal["open_meteo_live", "open_meteo_cache", "stale_cache", "unavailable"]
    is_stale: bool
    attribution: str | None
    reason: str | None = None


_CACHE: dict[str, tuple[float, WeatherSnapshot]] = {}


def clear_weather_cache() -> None:
    _CACHE.clear()


def _classify_weather(
    *, temperature_c: float | None, precipitation_mm: float | None, weather_code: int | None, cloud_cover: int | None
) -> WeatherCondition:
    if (precipitation_mm is not None and precipitation_mm > 0.1) or (weather_code in _RAIN_CODES):
        return "rain"
    if temperature_c is not None and temperature_c >= 32.0:
        return "hot"
    if temperature_c is not None and temperature_c <= 18.0:
        return "cold"
    if weather_code in _CLOUDY_CODES or (cloud_cover is not None and cloud_cover >= 70):
        return "cloudy"
    if temperature_c is not None:
        return "comfortable"
    return "unknown"


def get_city_weather(
    city: str | None,
    settings: Settings,
    *,
    user_lat: float | None = None,
    user_lng: float | None = None,
    http_client: httpx.Client | None = None,
) -> WeatherSnapshot:
    """Fetch current city weather via Open-Meteo with TTL caching and honest fallback."""
    city_label = city.strip() if city and city.strip() else None
    if not settings.weather_enabled:
        return WeatherSnapshot(
            available=False, city=city_label, condition="unknown",
            temperature_c=None, precipitation_mm=None, cloud_cover_pct=None, weather_code=None,
            observed_at=None, source="unavailable", is_stale=False, attribution=None,
            reason="Weather integration is disabled.",
        )

    # Open-Meteo free tier (`api.open-meteo.com`) is strictly non-commercial (CC BY 4.0).
    # In production, disable weather unless a commercial key, self-hosted endpoint, or explicit license acknowledgement is configured.
    if (
        settings.app_env.strip().lower() == "production"
        and "api.open-meteo.com" in settings.open_meteo_base_url.lower()
        and not settings.open_meteo_api_key.strip()
        and not settings.weather_license_acknowledged
    ):
        return WeatherSnapshot(
            available=False, city=city_label, condition="unknown",
            temperature_c=None, precipitation_mm=None, cloud_cover_pct=None, weather_code=None,
            observed_at=None, source="unavailable", is_stale=False, attribution=None,
            reason="Commercial weather license required; weather disabled in production.",
        )

    coords: tuple[float, float] | None = None
    if user_lat is not None and user_lng is not None:
        if (
            not math.isfinite(user_lat)
            or not math.isfinite(user_lng)
            or not (-90.0 <= user_lat <= 90.0)
            or not (-180.0 <= user_lng <= 180.0)
        ):
            return WeatherSnapshot(
                available=False, city=city_label, condition="unknown",
                temperature_c=None, precipitation_mm=None, cloud_cover_pct=None, weather_code=None,
                observed_at=None, source="unavailable", is_stale=False, attribution=None,
                reason="Invalid coordinates supplied.",
            )
        coords = (user_lat, user_lng)
    elif city_label:
        coords = DATASET_CITY_CENTROIDS.get(city_label.lower())

    if coords is None:
        return WeatherSnapshot(
            available=False, city=city_label, condition="unknown",
            temperature_c=None, precipitation_mm=None, cloud_cover_pct=None, weather_code=None,
            observed_at=None, source="unavailable", is_stale=False, attribution=None,
            reason="No verified coordinates available for this city.",
        )

    cache_key = f"{city_label.lower() if city_label else 'coords'}:{round(coords[0], 2)}:{round(coords[1], 2)}"
    now_mono = time.monotonic()
    cached = _CACHE.get(cache_key)
    if cached is not None and (now_mono - cached[0]) < settings.weather_cache_ttl_seconds:
        snap = cached[1]
        return WeatherSnapshot(
            **{**snap.__dict__, "source": "open_meteo_cache", "is_stale": False}
        )

    params: dict[str, object] = {
        "latitude": coords[0],
        "longitude": coords[1],
        "current": "temperature_2m,precipitation,weather_code,cloud_cover",
        "timezone": "auto",
    }
    if settings.open_meteo_api_key.strip():
        params["apikey"] = settings.open_meteo_api_key.strip()
    owned = http_client is None
    client = http_client or httpx.Client(timeout=settings.weather_timeout_seconds)
    try:
        resp = client.get(settings.open_meteo_base_url, params=params, timeout=settings.weather_timeout_seconds)
        if resp.status_code == 429:
            raise httpx.HTTPStatusError("rate limited", request=resp.request, response=resp)
        resp.raise_for_status()
        body = resp.json()
        if not isinstance(body, dict):
            raise ValueError("Weather payload must be a JSON object.")
        cur = body.get("current")
        if not isinstance(cur, dict):
            raise ValueError("Weather payload missing 'current' object.")
        temp_raw = cur.get("temperature_2m")
        temp = float(temp_raw) if temp_raw is not None else None
        if temp is not None and not math.isfinite(temp):
            raise ValueError("Non-finite temperature value.")
        precip_raw = cur.get("precipitation")
        precip = float(precip_raw) if precip_raw is not None else None
        if precip is not None and not math.isfinite(precip):
            raise ValueError("Non-finite precipitation value.")
        wcode = int(cur["weather_code"]) if cur.get("weather_code") is not None else None
        cloud = int(cur["cloud_cover"]) if cur.get("cloud_cover") is not None else None
        raw_time = cur.get("time")
        obs = str(raw_time).strip() if isinstance(raw_time, str) and raw_time.strip() else None
        cond = _classify_weather(
            temperature_c=temp, precipitation_mm=precip, weather_code=wcode, cloud_cover=cloud
        )
        snap = WeatherSnapshot(
            available=True,
            city=city_label,
            condition=cond,
            temperature_c=temp,
            precipitation_mm=precip,
            cloud_cover_pct=cloud,
            weather_code=wcode,
            observed_at=obs,
            source="open_meteo_live",
            is_stale=False,
            attribution=OPEN_METEO_ATTRIBUTION,
        )
        _CACHE[cache_key] = (now_mono, snap)
        return snap
    except Exception as exc:
        logger.warning(
            "weather_fetch_failed",
            extra={"extra_fields": {"city": city_label, "error_type": type(exc).__name__}},
        )
        if cached is not None:
            stale = cached[1]
            return WeatherSnapshot(
                **{
                    **stale.__dict__,
                    "source": "stale_cache",
                    "is_stale": True,
                    "reason": "Live weather unavailable; showing cached observation.",
                }
            )
        return WeatherSnapshot(
            available=False, city=city_label, condition="unknown",
            temperature_c=None, precipitation_mm=None, cloud_cover_pct=None, weather_code=None,
            observed_at=None, source="unavailable", is_stale=False, attribution=None,
            reason="Weather provider is temporarily unavailable.",
        )
    finally:
        if owned:
            client.close()
