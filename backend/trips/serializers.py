"""Request validation and response shaping for the HTTP API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from rest_framework import serializers

from trips.domain.checkpoints import SAMPLING_INTERVALS_MI
from trips.domain.geo import LatLng
from trips.domain.risk import RiskLevel
from trips.providers.base import Place
from trips.services import CheckpointResult, Heatmap, RouteResult, TripPlan, TripRequest
from trips.wiring import tz_at

MAX_LOAD_LB = 200_000
DEPARTURE_GRACE = timedelta(hours=1)


def level_key(level: RiskLevel | None) -> str | None:
    return None if level is None else level.name.lower()


class PlaceSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)


class TripRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_local = serializers.CharField(
        max_length=32,
        help_text="Wall-clock time at the origin, without offset, e.g. 2026-12-19T08:00",
    )
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=SAMPLING_INTERVALS_MI, default=25)

    def validate(self, data):
        o, d = data["origin"], data["destination"]
        if (o["lat"], o["lng"]) == (d["lat"], d["lng"]):
            raise serializers.ValidationError("Origin and destination must differ.")
        try:
            wall = datetime.fromisoformat(data["departure_local"])
        except ValueError:
            raise serializers.ValidationError(
                {"departure_local": "Use ISO format, e.g. 2026-12-19T08:00."}
            ) from None
        if wall.tzinfo is not None:
            raise serializers.ValidationError(
                {"departure_local": "Give the origin's local time without a UTC offset."}
            )
        origin_tz = ZoneInfo(tz_at((o["lat"], o["lng"])))
        departure = wall.replace(tzinfo=origin_tz).astimezone(UTC)
        now = datetime.now(UTC)
        latest = now + timedelta(days=settings.MAX_DEPARTURE_DAYS)
        if departure < now - DEPARTURE_GRACE:
            raise serializers.ValidationError({"departure_local": "Departure is in the past."})
        if departure > latest:
            raise serializers.ValidationError(
                {
                    "departure_local": f"Departure must be within "
                    f"{settings.MAX_DEPARTURE_DAYS} days (forecast horizon)."
                }
            )
        data["departure"] = departure
        data["origin_timezone"] = str(origin_tz)
        return data

    def to_trip_request(self) -> TripRequest:
        v = self.validated_data

        def place(p: dict) -> Place:
            return Place(name=p["name"], position=(p["lat"], p["lng"]))

        return TripRequest(
            origin=place(v["origin"]),
            destination=place(v["destination"]),
            departure=v["departure"],
            load_lb=v["load_lb"],
            interval_mi=int(v["interval_mi"]),
        )


# Responses are built by hand: they are read-only, shaped for the map, and a
# serializer class per dataclass would add ceremony without adding validation.


def _lnglat(p: LatLng) -> list[float]:
    return [round(p[1], 5), round(p[0], 5)]


def _checkpoint(c: CheckpointResult) -> dict:
    cp = c.checkpoint
    return {
        "index": cp.index,
        "position": _lnglat(cp.position),
        "mile": round(cp.mile, 2),
        "segment_miles": round(cp.segment_miles, 3),
        "eta": c.eta.isoformat(),
        "timezone": c.timezone,
        "weather": None
        if c.weather is None
        else {
            "wind_mph": round(c.weather.wind_mph, 1),
            "gust_mph": round(c.weather.gust_mph, 1),
            "rain_in_hr": round(c.weather.rain_in_hr, 3),
            "snow_in_hr": round(c.weather.snow_in_hr, 3),
        },
        "risk": None
        if c.risk is None
        else {
            "level": level_key(c.risk.level),
            "wind": level_key(c.risk.wind),
            "rain": level_key(c.risk.rain),
            "snow": level_key(c.risk.snow),
        },
    }


def _route(r: RouteResult, rank: int) -> dict:
    s = r.summary
    return {
        "index": r.index,
        "rank": rank,
        "summary": r.summary_text,
        "is_detour": r.is_detour,
        "distance_miles": round(s.distance_miles, 1),
        "duration_seconds": round(s.duration_seconds),
        "risk_miles": {level_key(k): round(v, 2) for k, v in s.risk_miles.items()},
        "no_data_miles": round(s.no_data_miles, 2),
        "average_risk": None if s.average_risk is None else round(s.average_risk, 3),
        "worst_level": level_key(s.worst_level),
        "polyline": [_lnglat(p) for p in r.polyline],
        "checkpoints": [_checkpoint(c) for c in r.checkpoints],
    }


def trip_plan_payload(plan: TripPlan, trip_id: str, origin_timezone: str) -> dict:
    rank = {idx: pos + 1 for pos, idx in enumerate(plan.recommendation.order)}
    return {
        "trip_id": trip_id,
        "departure": plan.request.departure.isoformat(),
        "origin_timezone": origin_timezone,
        "load_lb": plan.request.load_lb,
        "interval_mi": plan.request.interval_mi,
        "recommended": plan.recommendation.recommended,
        "no_safe_route": plan.recommendation.no_safe_route,
        "warnings": plan.warnings,
        "routes": [_route(r, rank[r.index]) for r in plan.routes],
    }


def heatmap_payload(h: Heatmap) -> dict:
    return {
        "start": h.start.isoformat(),
        "hours": h.hours,
        "cell_deg": h.cell_deg,
        "cells": [_lnglat(c) for c in h.cells],
        "encoding": "base64 uint8, hour-major [hour * n_cells + cell], 255 = no data",
        "layers": {
            "level": h.level,
            "wind_mph": h.wind_mph,
            "rain_hundredths_in_hr": h.rain_hundredths,
            "snow_tenths_in_hr": h.snow_tenths,
        },
    }
