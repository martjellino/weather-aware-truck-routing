"""Interfaces to third-party providers. The service depends only on these, so
tests use in-memory fakes and providers can be swapped (see docs/adr/0001)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from trips.domain.checkpoints import RoutePath
from trips.domain.forecast import HourlyForecast
from trips.domain.geo import LatLng


class ProviderError(Exception):
    """A provider failed or returned something unusable."""


@dataclass(frozen=True)
class ProviderRoute:
    path: RoutePath
    summary: str  # main roads, e.g. "I-80, I-76"


@dataclass(frozen=True)
class Place:
    name: str
    position: LatLng


class RoutingProvider(Protocol):
    def routes(
        self, origin: LatLng, destination: LatLng, via: LatLng | None = None
    ) -> list[ProviderRoute]:
        """Driving routes, best first. With `via`, a single route through that point."""
        ...


class WeatherProvider(Protocol):
    def forecasts(
        self, points: Sequence[LatLng], start: date, days: int
    ) -> list[HourlyForecast | None]:
        """An hourly forecast for each point, in the same order, covering
        start 00:00 UTC for `days` days. None means no forecast for that point."""
        ...


class Geocoder(Protocol):
    def suggest(self, query: str) -> list[Place]: ...
