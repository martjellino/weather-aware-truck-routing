"""In-memory providers for tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from trips.domain.checkpoints import RoutePath
from trips.domain.forecast import HourlyForecast
from trips.domain.geo import LatLng, haversine_mi
from trips.domain.risk import WeatherSample
from trips.providers.base import Place, ProviderRoute

CALM = WeatherSample(wind_mph=5, gust_mph=10, rain_in_hr=0, snow_in_hr=0)


def straight_route(a: LatLng, b: LatLng, mph: float = 50, n: int = 50, summary="") -> ProviderRoute:
    pts = [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
    legs = [haversine_mi(p, q) for p, q in zip(pts, pts[1:], strict=False)]
    return ProviderRoute(RoutePath.from_legs(pts, legs, [d / mph * 3600 for d in legs]), summary)


def via_route(
    a: LatLng, via: LatLng, b: LatLng, mph: float = 50, summary="detour"
) -> ProviderRoute:
    r1, r2 = straight_route(a, via, mph), straight_route(via, b, mph)
    pts = list(r1.path.points) + list(r2.path.points[1:])
    legs = [haversine_mi(p, q) for p, q in zip(pts, pts[1:], strict=False)]
    return ProviderRoute(RoutePath.from_legs(pts, legs, [d / mph * 3600 for d in legs]), summary)


def path_route(pts: list[LatLng], mph: float = 50, summary="spur") -> ProviderRoute:
    legs = [haversine_mi(p, q) for p, q in zip(pts, pts[1:], strict=False)]
    return ProviderRoute(RoutePath.from_legs(pts, legs, [d / mph * 3600 for d in legs]), summary)


class FakeRouting:
    def __init__(self, main: list[ProviderRoute], detours: bool = True):
        self.main = main
        self.detours = detours
        self.calls: list[LatLng | None] = []

    def routes(self, origin, destination, via=None):
        self.calls.append(via)
        if via is None:
            return list(self.main)
        return [via_route(origin, via, destination)] if self.detours else []


WeatherFn = Callable[[LatLng, datetime], WeatherSample | None]


class FakeWeather:
    """Forecast from 00:00 UTC on the requested date, given by fn(point, hour).
    `hours` overrides the window length (e.g. 0 for "no forecast")."""

    def __init__(self, fn: WeatherFn = lambda p, t: CALM, hours: int | None = None):
        self.fn = fn
        self.hours = hours
        self.requested: list[LatLng] = []

    def forecasts(self, points: Sequence[LatLng], start, days):
        self.requested.extend(points)
        t0 = datetime(start.year, start.month, start.day, tzinfo=UTC)
        hours = days * 24 if self.hours is None else self.hours
        return [
            HourlyForecast(t0, tuple(self.fn(p, t0 + timedelta(hours=h)) for h in range(hours)))
            for p in points
        ]


class FakeGeocoder:
    def suggest(self, query):
        return [Place(name=f"{query}, USA", position=(39.74, -104.99))]
