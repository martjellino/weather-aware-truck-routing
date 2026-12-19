from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from trips import wiring
from trips.services import TripPlanner

from .fakes import FakeGeocoder, FakeRouting, FakeWeather, straight_route

DENVER = {"name": "Denver, CO", "lat": 39.74, "lng": -104.99}
KC = {"name": "Kansas City, MO", "lat": 39.10, "lng": -94.58}


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    cache.clear()
    planner = TripPlanner(
        FakeRouting([straight_route((39.74, -104.99), (39.10, -94.58), summary="I-70")]),
        FakeWeather(),
        tz_at=wiring.tz_at,
    )
    monkeypatch.setattr(wiring, "get_planner", lambda: planner)
    monkeypatch.setattr(wiring, "get_geocoder", lambda: FakeGeocoder())


def local_departure(hours_from_now=2, tz="America/Denver"):
    t = datetime.now(ZoneInfo(tz)) + timedelta(hours=hours_from_now)
    return t.replace(tzinfo=None, second=0, microsecond=0).isoformat(timespec="minutes")


def body(**over):
    b = {
        "origin": DENVER,
        "destination": KC,
        "departure_local": local_departure(),
        "load_lb": 30_000,
        "interval_mi": 50,
    }
    b.update(over)
    return b


def test_plan_trip_then_heatmap():
    client = APIClient()
    res = client.post("/api/trips", body(), format="json")
    assert res.status_code == 201, res.content
    data = res.json()
    assert data["origin_timezone"] == "America/Denver"
    assert len(data["routes"]) == 3
    assert sorted(r["rank"] for r in data["routes"]) == [1, 2, 3]
    rec = data["routes"][data["recommended"]]
    assert rec["rank"] == 1
    cp = rec["checkpoints"][0]
    assert cp["risk"]["level"] == "low"
    assert cp["position"] == [-104.99, 39.74]  # [lng, lat]
    assert set(rec["risk_miles"]) == {"low", "moderate", "high", "severe", "no_travel"}

    hm = client.get(f"/api/trips/{data['trip_id']}/heatmap")
    assert hm.status_code == 200
    assert hm.json()["hours"] == 48
    assert len(hm.json()["cells"]) > 0


def test_departure_is_origin_local_time():
    client = APIClient()
    local = local_departure(hours_from_now=3)
    data = client.post("/api/trips", body(departure_local=local), format="json").json()
    expected = datetime.fromisoformat(local).replace(tzinfo=ZoneInfo("America/Denver"))
    assert datetime.fromisoformat(data["departure"]) == expected


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"interval_mi": 15}, "interval_mi"),
        ({"load_lb": -1}, "load_lb"),
        ({"departure_local": "2026-12-19T08:00-05:00"}, "departure_local"),
        ({"departure_local": "tomorrow"}, "departure_local"),
        ({"departure_local": local_departure(hours_from_now=-5)}, "departure_local"),
        ({"departure_local": local_departure(hours_from_now=24 * 6)}, "departure_local"),
    ],
)
def test_validation(over, field):
    res = APIClient().post("/api/trips", body(**over), format="json")
    assert res.status_code == 400
    assert field in res.json()


def test_same_origin_and_destination_rejected():
    res = APIClient().post("/api/trips", body(destination=DENVER), format="json")
    assert res.status_code == 400


def test_unknown_trip_heatmap_404():
    assert APIClient().get("/api/trips/nope/heatmap").status_code == 404


def test_heatmap_needs_no_server_state(settings):
    """A different instance (empty cache) can serve the heatmap from the trip_id alone."""
    from django.core.cache import cache

    client = APIClient()
    trip_id = client.post("/api/trips", body(), format="json").json()["trip_id"]
    cache.clear()
    assert client.get(f"/api/trips/{trip_id}/heatmap").status_code == 200


def test_expired_trip_heatmap_404(settings):
    client = APIClient()
    trip_id = client.post("/api/trips", body(), format="json").json()["trip_id"]
    settings.TRIP_TOKEN_MAX_AGE = -1
    assert client.get(f"/api/trips/{trip_id}/heatmap").status_code == 404


def test_geocode_proxy():
    client = APIClient()
    assert client.get("/api/geocode?q=de").json() == {"results": []}
    res = client.get("/api/geocode?q=Denver")
    assert res.json()["results"][0]["name"] == "Denver, USA"
