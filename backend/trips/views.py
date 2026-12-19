from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from trips import wiring
from trips.providers.base import ProviderError
from trips.serializers import TripRequestSerializer, heatmap_payload, trip_plan_payload
from trips.services import NoRouteFound

log = logging.getLogger(__name__)


def _trip_key(trip_id: str) -> str:
    return f"trip:{trip_id}"


def _error(message: str, code: int) -> Response:
    return Response({"detail": message}, status=code)


class TripsView(APIView):
    """POST a Trip Request. Returns Route Options, Checkpoints, risk and the recommendation."""

    throttle_scope = "trips"

    def post(self, request: Request) -> Response:
        ser = TripRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        req = ser.to_trip_request()
        try:
            plan = wiring.get_planner().plan(req)
        except NoRouteFound as e:
            return _error(str(e), status.HTTP_422_UNPROCESSABLE_ENTITY)
        except ProviderError:
            log.exception("provider failure while planning")
            return _error("A routing or weather provider is unavailable. Please retry.", 502)

        trip_id = uuid.uuid4().hex
        # Keep just enough for the heatmap request that follows.
        cache.set(
            _trip_key(trip_id),
            {
                "polylines": [r.polyline for r in plan.routes],
                "departure": req.departure.isoformat(),
                "load_lb": req.load_lb,
            },
            timeout=settings.TRIP_CACHE_TTL,
        )
        return Response(
            trip_plan_payload(plan, trip_id, ser.validated_data["origin_timezone"]),
            status=status.HTTP_201_CREATED,
        )


class HeatmapView(APIView):
    """GET the 0–48 h risk/weather grid over the Trip Corridor of a planned trip."""

    throttle_scope = "trips"

    def get(self, request: Request, trip_id: str) -> Response:
        trip = cache.get(_trip_key(trip_id))
        if trip is None:
            return _error("Trip not found or expired; plan it again.", 404)
        try:
            heatmap = wiring.get_planner().heatmap(
                trip["polylines"], datetime.fromisoformat(trip["departure"]), trip["load_lb"]
            )
        except ProviderError:
            log.exception("provider failure while building heatmap")
            return _error("The weather provider is unavailable. Please retry.", 502)
        return Response(heatmap_payload(heatmap))


class GeocodeView(APIView):
    """GET ?q=… US address autocomplete, proxied so the Mapbox token stays server-side."""

    throttle_scope = "geocode"

    def get(self, request: Request) -> Response:
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 3:
            return Response({"results": []})
        key = "geo:" + hashlib.sha256(q.lower()[:200].encode()).hexdigest()[:32]
        results = cache.get(key)
        if results is None:
            try:
                places = wiring.get_geocoder().suggest(q[:200])
            except ProviderError:
                log.exception("geocoder failure")
                return _error("Address search is unavailable. Please retry.", 502)
            results = [{"name": p.name, "lat": p.position[0], "lng": p.position[1]} for p in places]
            cache.set(key, results, timeout=24 * 3600)
        return Response({"results": results})


class HealthView(APIView):
    throttle_classes: list = []

    def get(self, request: Request) -> Response:
        return Response({"ok": True})
