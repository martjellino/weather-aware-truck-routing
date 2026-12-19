import base64
from datetime import UTC, datetime, timedelta

import pytest

from trips.domain.grid import corridor_cells
from trips.domain.risk import RiskLevel as R
from trips.domain.risk import WeatherSample
from trips.providers.base import Place
from trips.services import NoRouteFound, TripPlanner, TripRequest

from .fakes import CALM, FakeRouting, FakeWeather, straight_route

DENVER = (39.74, -104.99)
KC = (39.10, -94.58)  # about 560 mi east


def request(depart_in_h=2, load=20_000, interval=25):
    dep = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(
        hours=depart_in_h
    )
    return TripRequest(Place("Denver", DENVER), Place("KC", KC), dep, load, interval)


def planner(routing, weather):
    return TripPlanner(routing, weather, tz_at=lambda p: "America/Denver")


def test_fills_to_three_routes_with_distinct_detours():
    routing = FakeRouting([straight_route(DENVER, KC, summary="I-70")])
    plan = planner(routing, FakeWeather()).plan(request())
    assert len(plan.routes) == 3
    assert [r.is_detour for r in plan.routes] == [False, True, True]
    assert routing.calls[0] is None and all(v is not None for v in routing.calls[1:])


def test_detour_with_dead_end_spur_is_replaced_by_next_offset():
    from trips.domain.detours import DETOUR_OFFSET_FRACTIONS, detour_via_points

    from .fakes import path_route, via_route

    first_offset = set(detour_via_points(DENVER, KC, DETOUR_OFFSET_FRACTIONS[0]))

    class SpurRouting(FakeRouting):
        def routes(self, origin, destination, via=None):
            self.calls.append(via)
            if via is None:
                return [straight_route(DENVER, KC, summary="I-70")]
            if via in first_offset:
                # Out to the via-point, about 30 mi up a dead end and back, then on
                spur_end = (via[0] + 0.45, via[1])
                legs = [
                    straight_route(origin, via),
                    straight_route(via, spur_end, n=15),
                    straight_route(spur_end, via, n=15),
                    straight_route(via, destination),
                ]
                pts = list(legs[0].path.points)
                for leg in legs[1:]:
                    pts += list(leg.path.points[1:])
                return [path_route(pts)]
            return [via_route(origin, via, destination)]

    routing = SpurRouting([])
    plan = planner(routing, FakeWeather()).plan(request())
    assert len(plan.routes) == 3
    assert len(routing.calls) > 3  # the first offset's detours were rejected
    assert all(v not in first_offset for v in routing.calls[-2:])


def test_duplicate_detours_are_discarded():
    class SameRouting(FakeRouting):
        def routes(self, origin, destination, via=None):
            return [straight_route(DENVER, KC)]

    plan = planner(SameRouting([]), FakeWeather()).plan(request())
    assert len(plan.routes) == 1
    assert any("Only 1 distinct route" in w for w in plan.warnings)


def test_no_route_raises():
    with pytest.raises(NoRouteFound):
        planner(FakeRouting([]), FakeWeather()).plan(request())


def test_checkpoints_get_weather_at_their_eta():
    # Storm everywhere from 4 h after departure. At 50 mph, checkpoints past
    # mile 200 arrive after that and must be classified Severe (snow 2.5 in/hr).
    req = request(depart_in_h=1)
    storm_from = req.departure + timedelta(hours=4)

    def wx(p, t):
        return WeatherSample(5, 5, 0, 2.5) if t >= storm_from else CALM

    plan = planner(
        FakeRouting([straight_route(DENVER, KC, mph=50)], detours=False), FakeWeather(wx)
    ).plan(req)
    for c in plan.routes[0].checkpoints:
        arrives_in_storm = c.eta >= storm_from - timedelta(minutes=30)  # nearest-hour rounding
        assert c.risk.level == (R.SEVERE if arrives_in_storm else R.LOW), c.checkpoint.mile
        assert c.eta == req.departure + timedelta(seconds=c.checkpoint.elapsed_seconds)


def test_load_changes_the_recommendation():
    # Route 0 is faster but crosses 47 mph wind; route 1 is slower and calm.
    windy = straight_route(DENVER, KC, mph=60, summary="windy")
    calm = straight_route(
        (DENVER[0] + 1.5, DENVER[1]), (KC[0] + 1.5, KC[1]), mph=45, summary="calm"
    )

    def wx(p, t):
        return WeatherSample(47, 60, 0, 0) if p[0] < 40.3 else CALM

    for load, expected_level in ((20_000, R.SEVERE), (35_000, R.NO_TRAVEL)):
        plan = planner(FakeRouting([windy, calm], detours=False), FakeWeather(wx)).plan(
            request(load=load)
        )
        assert plan.routes[0].summary.worst_level == expected_level
        assert plan.recommendation.recommended == 1


def test_no_safe_route_warning():
    plan = planner(
        FakeRouting([straight_route(DENVER, KC)], detours=False),
        FakeWeather(lambda p, t: WeatherSample(60, 70, 0, 0)),
    ).plan(request())
    assert plan.recommendation.no_safe_route
    assert any("No safe route" in w for w in plan.warnings)


def test_checkpoints_beyond_forecast_are_unscored():
    plan = planner(
        FakeRouting([straight_route(DENVER, KC, mph=50)], detours=False),
        FakeWeather(hours=0),
    ).plan(request())
    s = plan.routes[0].summary
    assert s.average_risk is None
    assert s.no_data_miles == pytest.approx(s.distance_miles)
    assert any("outside the forecast" in w for w in plan.warnings)


def test_weather_is_fetched_once_per_grid_cell():
    weather = FakeWeather()
    planner(FakeRouting([straight_route(DENVER, KC)]), weather).plan(request(interval=10))
    assert len(weather.requested) == len(set(weather.requested))


def test_heatmap_frames_follow_departure_and_load():
    req = request(depart_in_h=0)
    storm_at = req.departure + timedelta(hours=10)

    def wx(p, t):
        return WeatherSample(50, 60, 0.3, 0) if t == storm_at else CALM

    p = planner(FakeRouting([straight_route(DENVER, KC)]), FakeWeather(wx))
    h = p.heatmap(corridor_cells([[DENVER, KC]]), req.departure, load_lb=35_000)
    n = len(h.cells)
    level = base64.b64decode(h.level)
    rain = base64.b64decode(h.rain_hundredths)
    assert len(level) == n * 49
    assert set(level[:n]) == {int(R.LOW)}
    assert set(level[10 * n : 11 * n]) == {int(R.NO_TRAVEL)}  # 50 mph with > 30,000 lb
    assert set(rain[10 * n : 11 * n]) == {30}
