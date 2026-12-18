"""Server-side cache in front of the weather provider.

Points are keyed by rounded coordinates and the requested window (start date
and length). Every trip departing on the same UTC date therefore shares
entries. The TTL (1 h by default) picks up forecast model updates.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any, Protocol

from trips.domain.forecast import HourlyForecast
from trips.domain.geo import LatLng

from .base import WeatherProvider

_MISSING = "none"


class CacheLike(Protocol):
    def get_many(self, keys: list[str]) -> dict[str, Any]: ...
    def set_many(self, data: dict[str, Any], timeout: int | None = ...) -> Any: ...


class CachedWeather:
    def __init__(self, inner: WeatherProvider, cache: CacheLike, ttl_seconds: int = 3600):
        self.inner = inner
        self.cache = cache
        self.ttl = ttl_seconds

    def forecasts(
        self, points: Sequence[LatLng], start: date, days: int
    ) -> list[HourlyForecast | None]:
        keys = [f"wx:{start.isoformat()}+{days}:{p[0]:.4f},{p[1]:.4f}" for p in points]
        hits = self.cache.get_many(list(set(keys)))
        missing = sorted({k: p for k, p in zip(keys, points, strict=True) if k not in hits}.items())
        if missing:
            fetched = self.inner.forecasts([p for _, p in missing], start, days)
            new = {
                k: (f if f is not None else _MISSING)
                for (k, _), f in zip(missing, fetched, strict=True)
            }
            self.cache.set_many(new, timeout=self.ttl)
            hits.update(new)
        return [None if hits[k] == _MISSING else hits[k] for k in keys]
