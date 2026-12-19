"""Planning a trip: routes → Checkpoints → weather at ETA → risk → recommendation.

Depends only on the provider interfaces, so it runs against fakes in tests.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from trips.domain.checkpoints import Checkpoint, place_checkpoints
from trips.domain.detours import (
    DETOUR_OFFSET_FRACTIONS,
    detour_via_points,
    is_distinct,
    is_plausible_detour,
)
from trips.domain.forecast import HourlyForecast
from trips.domain.geo import LatLng, simplify
from trips.domain.grid import GRID_DEG, Cell, cell_center, cell_of, corridor_cells
from trips.domain.ranking import Recommendation, RouteSummary, ScoredSegment, recommend, summarize
from trips.domain.risk import CheckpointRisk, WeatherSample, classify
from trips.providers.base import (
    Place,
    ProviderError,
    ProviderRoute,
    RoutingProvider,
    WeatherProvider,
)

ROUTE_OPTIONS = 3
HEATMAP_HOURS = 48
NO_DATA = 255  # byte value for "no forecast" in the heatmap arrays
# Forecast window: from 00:00 UTC on the departure date, so it covers the 48 h
# heatmap and trips of up to about 72 h. A fixed start per date lets trips
# share cached forecasts.
FORECAST_WINDOW_DAYS = 4


@dataclass(frozen=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime  # timezone-aware
    load_lb: float
    interval_mi: int


@dataclass(frozen=True)
class CheckpointResult:
    checkpoint: Checkpoint
    eta: datetime
    timezone: str
    weather: WeatherSample | None
    risk: CheckpointRisk | None


@dataclass(frozen=True)
class RouteResult:
    index: int
    summary_text: str
    is_detour: bool
    polyline: list[LatLng]  # simplified, for display
    checkpoints: list[CheckpointResult]
    summary: RouteSummary


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    routes: list[RouteResult]
    recommendation: Recommendation
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Heatmap:
    start: datetime  # Forecast Hour 0 = departure
    hours: int
    cell_deg: float
    cells: list[LatLng]  # cell centres
    # Each is len(hours + 1) * len(cells) bytes, hour-major, base64-encoded.
    level: str
    wind_mph: str  # whole mph, 0–254
    rain_hundredths: str  # 0.01 in/hr steps, 0–254
    snow_tenths: str  # 0.1 in/hr steps, 0–254


class NoRouteFound(Exception):
    pass


def _clamp_byte(v: float) -> int:
    return max(0, min(254, round(v)))


class TripPlanner:
    def __init__(
        self,
        routing: RoutingProvider,
        weather: WeatherProvider,
        tz_at: Callable[[LatLng], str],
    ):
        self.routing = routing
        self.weather = weather
        self.tz_at = tz_at

    # Route Options

    def route_options(
        self, origin: LatLng, destination: LatLng
    ) -> list[tuple[ProviderRoute, bool]]:
        """Up to three distinct routes. The flag marks forced via-point detours."""
        found = [(r, False) for r in self.routing.routes(origin, destination)[:ROUTE_OPTIONS]]
        if not found:
            raise NoRouteFound("No driving route between these places.")
        fastest = min((r for r, _ in found), key=lambda r: r.path.total_seconds)
        for fraction in DETOUR_OFFSET_FRACTIONS:
            if len(found) >= ROUTE_OPTIONS:
                break
            # Both sides of one offset in parallel: each is a separate provider call.
            vias = detour_via_points(origin, destination, fraction)
            with ThreadPoolExecutor(max_workers=len(vias) or 1) as pool:
                results = list(pool.map(lambda v: self._detour(origin, destination, v), vias))
            for cand in results:
                if len(found) >= ROUTE_OPTIONS:
                    break
                if (
                    cand is not None
                    and is_plausible_detour(cand.path, fastest.path)
                    and is_distinct(cand.path.points, [r.path.points for r, _ in found])
                ):
                    found.append((cand, True))
        return found

    def _detour(self, origin: LatLng, destination: LatLng, via: LatLng) -> ProviderRoute | None:
        try:
            candidates = self.routing.routes(origin, destination, via=via)
        except ProviderError:
            return None  # a detour is best-effort; the main routes still stand
        return candidates[0] if candidates else None

    # Weather

    def _forecasts_by_cell(
        self, cells: Sequence[Cell], departure: datetime
    ) -> dict[Cell, HourlyForecast | None]:
        unique = sorted(set(cells))
        start = departure.astimezone(UTC).date()
        fcs = self.weather.forecasts([cell_center(c) for c in unique], start, FORECAST_WINDOW_DAYS)
        return dict(zip(unique, fcs, strict=True))

    # Plan

    def plan(self, req: TripRequest) -> TripPlan:
        options = self.route_options(req.origin.position, req.destination.position)

        per_route_cps = [place_checkpoints(r.path, req.interval_mi) for r, _ in options]
        forecasts = self._forecasts_by_cell(
            [cell_of(cp.position) for cps in per_route_cps for cp in cps], req.departure
        )

        routes: list[RouteResult] = []
        no_data_checkpoints = 0
        for i, ((route, is_detour), cps) in enumerate(zip(options, per_route_cps, strict=True)):
            results = []
            for cp in cps:
                eta = req.departure + timedelta(seconds=cp.elapsed_seconds)
                fc = forecasts.get(cell_of(cp.position))
                wx = fc.at(eta) if fc else None
                risk = classify(wx, req.load_lb) if wx else None
                no_data_checkpoints += risk is None
                results.append(CheckpointResult(cp, eta, self.tz_at(cp.position), wx, risk))
            summary = summarize(
                [
                    ScoredSegment(r.checkpoint.segment_miles, r.risk and r.risk.level)
                    for r in results
                ],
                duration_seconds=route.path.total_seconds,
                distance_miles=route.path.total_miles,
            )
            routes.append(
                RouteResult(
                    index=i,
                    summary_text=route.summary,
                    is_detour=is_detour,
                    polyline=simplify(list(route.path.points)),
                    checkpoints=results,
                    summary=summary,
                )
            )

        rec = recommend([r.summary for r in routes])
        warnings = []
        if rec.no_safe_route:
            warnings.append(
                "No safe route: every option crosses No Travel conditions. "
                "Consider delaying departure."
            )
        if len(routes) < ROUTE_OPTIONS:
            warnings.append(f"Only {len(routes)} distinct route(s) found for this trip.")
        if no_data_checkpoints:
            warnings.append(
                f"{no_data_checkpoints} checkpoint(s) fall outside the forecast and are not scored."
            )
        return TripPlan(request=req, routes=routes, recommendation=rec, warnings=warnings)

    # Heatmap

    def heatmap(
        self, polylines: Sequence[Sequence[LatLng]], departure: datetime, load_lb: float
    ) -> Heatmap:
        cells = corridor_cells(polylines)
        forecasts = self._forecasts_by_cell(cells, departure)
        n, frames = len(cells), HEATMAP_HOURS + 1
        level = bytearray([NO_DATA]) * (n * frames)
        wind, rain, snow = bytearray(level), bytearray(level), bytearray(level)
        for h in range(frames):
            t = departure + timedelta(hours=h)
            base = h * n
            for j, cell in enumerate(cells):
                fc = forecasts[cell]
                wx = fc.at(t) if fc else None
                if wx is None:
                    continue
                level[base + j] = int(classify(wx, load_lb).level)
                wind[base + j] = _clamp_byte(wx.wind_mph)
                rain[base + j] = _clamp_byte(wx.rain_in_hr * 100)
                snow[base + j] = _clamp_byte(wx.snow_in_hr * 10)

        def b64(b: bytearray) -> str:
            return base64.b64encode(bytes(b)).decode("ascii")

        return Heatmap(
            start=departure,
            hours=HEATMAP_HOURS,
            cell_deg=GRID_DEG,
            cells=[cell_center(c) for c in cells],
            level=b64(level),
            wind_mph=b64(wind),
            rain_hundredths=b64(rain),
            snow_tenths=b64(snow),
        )
