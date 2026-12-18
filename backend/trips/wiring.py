"""Builds the real providers from settings. Views get their collaborators from
here, so tests can monkeypatch these functions to inject fakes."""

from __future__ import annotations

from functools import cache, lru_cache

from django.conf import settings
from django.core.cache import cache as django_cache
from timezonefinder import TimezoneFinder

from trips.domain.geo import LatLng
from trips.providers.base import Geocoder
from trips.providers.cached import CachedWeather
from trips.providers.mapbox import MapboxGeocoder, MapboxRouting
from trips.providers.openmeteo import OpenMeteoWeather
from trips.services import TripPlanner


@cache
def _tf() -> TimezoneFinder:
    return TimezoneFinder()


@lru_cache(maxsize=50_000)
def _tz_cached(lat2: float, lng2: float) -> str:
    return _tf().timezone_at(lat=lat2, lng=lng2) or "UTC"


def tz_at(p: LatLng) -> str:
    # Round to about 1 km: plenty for timezone borders, and it makes the cache hit.
    return _tz_cached(round(p[0], 2), round(p[1], 2))


@cache
def get_planner() -> TripPlanner:
    return TripPlanner(
        routing=MapboxRouting(settings.MAPBOX_TOKEN),
        weather=CachedWeather(OpenMeteoWeather(), django_cache, settings.WEATHER_CACHE_TTL),
        tz_at=tz_at,
    )


@cache
def get_geocoder() -> Geocoder:
    return MapboxGeocoder(settings.MAPBOX_TOKEN)
