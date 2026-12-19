"""Parsing real-shaped provider payloads (no network)."""

from datetime import date

import httpx
import pytest
import respx

from trips.domain.geo import METERS_PER_MILE
from trips.providers.base import ProviderError
from trips.providers.cached import CachedWeather
from trips.providers.mapbox import MapboxRouting, parse_route
from trips.providers.openmeteo import FORECAST_URL, OpenMeteoWeather, parse_location

MAPBOX_ROUTE = {
    "geometry": {"coordinates": [[-105.0, 39.7], [-104.0, 39.7], [-103.0, 39.7]]},
    "duration": 7200,
    "distance": 2 * 50 * METERS_PER_MILE,
    "legs": [
        {
            "summary": "I-70",
            "annotation": {
                "distance": [50 * METERS_PER_MILE, 50 * METERS_PER_MILE],
                "duration": [1800, 5400],
            },
        }
    ],
}


def test_parse_mapbox_route_uses_per_segment_durations():
    r = parse_route(MAPBOX_ROUTE)
    assert r.summary == "I-70"
    assert r.path.points[0] == (39.7, -105.0)  # flipped to (lat, lng)
    assert r.path.cum_miles == pytest.approx((0, 50, 100))
    assert r.path.cum_seconds == pytest.approx((0, 1800, 7200))


def test_parse_mapbox_route_falls_back_on_mismatched_annotations():
    raw = {
        **MAPBOX_ROUTE,
        "legs": [{"summary": "", "annotation": {"distance": [1], "duration": [1]}}],
    }
    r = parse_route(raw)
    assert r.path.total_seconds == pytest.approx(7200)


@respx.mock
def test_mapbox_no_route_is_empty_and_errors_raise():
    route = respx.get(url__startswith="https://api.mapbox.com/directions")
    route.mock(return_value=httpx.Response(200, json={"code": "NoRoute", "routes": []}))
    assert MapboxRouting("t").routes((0, 0), (1, 1)) == []
    route.mock(return_value=httpx.Response(401, json={"message": "Not Authorized"}))
    with pytest.raises(ProviderError):
        MapboxRouting("t").routes((0, 0), (1, 1))


OM_LOCATION = {
    "hourly": {
        "time": ["2026-12-18T00:00", "2026-12-18T01:00"],
        "wind_speed_10m": [12.0, None],
        "wind_gusts_10m": [20.0, 25.0],
        "rain": [0.05, 0.0],
        "showers": [0.10, 0.0],
        "snowfall": [0.0, 0.0],
    }
}


def test_parse_open_meteo_sums_rain_and_showers_and_keeps_gaps():
    f = parse_location(OM_LOCATION)
    assert f.start.isoformat() == "2026-12-18T00:00:00+00:00"
    assert f.samples[0].rain_in_hr == pytest.approx(0.15)
    assert f.samples[0].wind_mph == 12.0
    assert f.samples[1] is None


@respx.mock
def test_open_meteo_batches_and_requests_imperial_units():
    route = respx.get(FORECAST_URL).mock(
        side_effect=lambda req: httpx.Response(
            200, json=[OM_LOCATION] * len(req.url.params["latitude"].split(","))
        )
    )
    pts = [(39.0 + i / 100, -100.0) for i in range(150)]
    out = OpenMeteoWeather().forecasts(pts, date(2026, 12, 18), 4)
    assert len(out) == 150
    assert route.call_count == 2
    params = route.calls[0].request.url.params
    assert params["wind_speed_unit"] == "mph" and params["precipitation_unit"] == "inch"
    assert (params["start_date"], params["end_date"]) == ("2026-12-18", "2026-12-21")


class DictCache:
    def __init__(self):
        self.d = {}

    def get_many(self, keys):
        return {k: self.d[k] for k in keys if k in self.d}

    def set_many(self, data, timeout=None):
        self.d.update(data)


def test_cached_weather_only_fetches_misses():
    class Inner:
        calls = []

        def forecasts(self, pts, start, days):
            self.calls.append(list(pts))
            return [None if p[0] < 0 else parse_location(OM_LOCATION) for p in pts]

    inner = Inner()
    cw = CachedWeather(inner, DictCache())
    d = date(2026, 12, 18)
    first = cw.forecasts([(1.0, 1.0), (-1.0, 1.0)], d, 4)
    second = cw.forecasts([(1.0, 1.0), (-1.0, 1.0), (2.0, 2.0)], d, 4)
    third = cw.forecasts([(1.0, 1.0)], date(2026, 12, 19), 4)  # other window: a miss
    assert first[1] is None and second[1] is None  # a cached "no forecast" stays None
    assert third[0] is not None
    assert inner.calls == [[(-1.0, 1.0), (1.0, 1.0)], [(2.0, 2.0)], [(1.0, 1.0)]]


@respx.mock
def test_geocoder_requests_only_types_v6_accepts():
    from trips.providers.mapbox import GEOCODE_URL, MapboxGeocoder

    route = respx.get(GEOCODE_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-104.98, 39.74]},
                        "properties": {"full_address": "Denver, Colorado, United States"},
                    }
                ]
            },
        )
    )
    places = MapboxGeocoder("t").suggest("Denver")
    assert places[0].position == (39.74, -104.98)
    v6_types = {
        "country",
        "region",
        "postcode",
        "district",
        "place",
        "locality",
        "neighborhood",
        "street",
        "block",
        "address",
        "secondary_address",
    }
    assert set(route.calls[0].request.url.params["types"].split(",")) <= v6_types
