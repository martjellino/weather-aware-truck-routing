"""Mapbox Directions (routing) and Geocoding v6 (autocomplete)."""

from __future__ import annotations

import logging

import httpx

from trips.domain.checkpoints import RoutePath
from trips.domain.geo import METERS_PER_MILE, LatLng

from .base import Place, ProviderError, ProviderRoute

log = logging.getLogger(__name__)

DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving-traffic/{coords}"
GEOCODE_URL = "https://api.mapbox.com/search/geocode/v6/forward"


def _lnglat(p: LatLng) -> str:
    return f"{p[1]:.6f},{p[0]:.6f}"


def parse_route(raw: dict) -> ProviderRoute:
    """Turn one Mapbox route (geojson geometry + per-leg annotations) into a ProviderRoute."""
    points = [(lat, lng) for lng, lat in raw["geometry"]["coordinates"]]
    dists: list[float] = []
    durs: list[float] = []
    for leg in raw.get("legs", []):
        ann = leg.get("annotation") or {}
        dists.extend(ann.get("distance") or [])
        durs.extend(ann.get("duration") or [])

    if len(dists) == len(points) - 1 and len(durs) == len(points) - 1:
        path = RoutePath.from_legs(points, [d / METERS_PER_MILE for d in dists], durs)
    else:
        # Multi-leg responses can repeat the via vertex. Fall back to spreading
        # the total duration by distance rather than misaligning the arrays.
        log.warning(
            "annotation length mismatch (%d pts, %d legs); spreading duration",
            len(points),
            len(dists),
        )
        path = RoutePath.from_points_and_total_seconds(points, float(raw["duration"]))

    summary = ", ".join(s for s in (leg.get("summary", "") for leg in raw.get("legs", [])) if s)
    return ProviderRoute(path=path, summary=summary)


class MapboxRouting:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.token = token
        self.client = client or httpx.Client(timeout=20)

    def routes(
        self, origin: LatLng, destination: LatLng, via: LatLng | None = None
    ) -> list[ProviderRoute]:
        stops = [origin, via, destination] if via else [origin, destination]
        params = {
            "access_token": self.token,
            "alternatives": "false" if via else "true",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "distance,duration",
            "steps": "false",
        }
        url = DIRECTIONS_URL.format(coords=";".join(_lnglat(p) for p in stops))
        try:
            resp = self.client.get(url, params=params)
        except httpx.HTTPError as e:
            raise ProviderError(f"routing request failed: {e}") from e
        body = (
            resp.json()
            if resp.headers.get("content-type", "").startswith("application/json")
            else {}
        )
        if resp.status_code != 200 or body.get("code") != "Ok":
            if body.get("code") in ("NoRoute", "NoSegment"):
                return []
            raise ProviderError(f"routing error {resp.status_code}: {body.get('message', '')}")
        return [parse_route(r) for r in body.get("routes", [])]


class MapboxGeocoder:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.token = token
        self.client = client or httpx.Client(timeout=10)

    def suggest(self, query: str) -> list[Place]:
        params = {
            "q": query,
            "access_token": self.token,
            "country": "us",
            "autocomplete": "true",
            "limit": "6",
            # Geocoding v6 has no "poi" type (it answers 422 VALIDATION_ERROR).
            "types": "address,street,place,locality,postcode",
        }
        try:
            resp = self.client.get(GEOCODE_URL, params=params)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise ProviderError(f"geocoding failed: {e}") from e
        places = []
        for f in resp.json().get("features", []):
            lng, lat = f["geometry"]["coordinates"]
            props = f.get("properties", {})
            name = props.get("full_address") or props.get("place_formatted") or props.get("name")
            places.append(Place(name=name, position=(lat, lng)))
        return places
