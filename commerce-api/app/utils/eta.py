"""Transparent Haversine delivery ETA calculation using verified dataset centroids.

ETA = preparation time + distance-based travel time.
- When both restaurant and user coordinates exist: uses exact Haversine distance
  divided by `avg_speed_kmh` (`basis = "coordinates"`).
- When user coordinates are absent and the user's city matches one of the 6
  official dataset cities: uses the mean centroid of that city's 20 dataset
  restaurants (`basis = "city_centroid_fallback"`).
- Otherwise (e.g., an external city like "Lucknow"): uses the configured
  `fallback_travel_minutes` without fabricating geographic coordinates
  (`basis = "default_fallback"`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Verified mean centroids computed directly from data/raw/twiggy_genie_v1/restaurants.json.
DATASET_CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.96801, 77.58710),
    "chennai": (13.06893, 80.27467),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "mumbai": (19.05897, 72.87822),
    "pune": (18.51159, 73.87447),
}


@dataclass(frozen=True)
class EtaEstimate:
    """Computed delivery ETA with explicit transparency on calculation basis."""

    eta_minutes: int
    distance_km: float | None
    travel_minutes: int
    basis: str


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS-84 points."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c


def estimate_delivery_eta(
    *,
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    avg_speed_kmh: float = 25.0,
    fallback_travel_minutes: int = 15,
) -> EtaEstimate:
    """Estimate delivery ETA = prep_minutes + travel_minutes."""
    if user_lat is not None and user_lng is not None:
        dist = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
        travel = max(5, math.ceil((dist / avg_speed_kmh) * 60))
        return EtaEstimate(
            eta_minutes=prep_minutes + travel,
            distance_km=round(dist, 2),
            travel_minutes=travel,
            basis="coordinates",
        )

    if user_city:
        centroid = DATASET_CITY_CENTROIDS.get(user_city.strip().lower())
        if centroid is not None:
            dist = haversine_km(restaurant_lat, restaurant_lng, centroid[0], centroid[1])
            travel = max(5, math.ceil((dist / avg_speed_kmh) * 60))
            return EtaEstimate(
                eta_minutes=prep_minutes + travel,
                distance_km=round(dist, 2),
                travel_minutes=travel,
                basis="city_centroid_fallback",
            )

    return EtaEstimate(
        eta_minutes=prep_minutes + fallback_travel_minutes,
        distance_km=None,
        travel_minutes=fallback_travel_minutes,
        basis="default_fallback",
    )
