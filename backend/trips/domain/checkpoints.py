"""Placing Checkpoints along a Route Option and computing their ETA offsets.

Checkpoints sit at the origin, every Sampling Interval, and at the
destination. Each Checkpoint Segment runs from the midpoint to the previous
Checkpoint to the midpoint to the next one. The segments therefore tile the
whole route exactly, and a Checkpoint stands for the road around it.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from itertools import pairwise

from .geo import LatLng, haversine_mi, lerp

SAMPLING_INTERVALS_MI = (10, 25, 50)
# Don't add a separate destination Checkpoint when the last interval mark is
# effectively at the destination already.
_DEDUP_EPSILON_MI = 0.05


@dataclass(frozen=True)
class RoutePath:
    """A route's polyline with the cumulative distance and drive time at each vertex."""

    points: tuple[LatLng, ...]
    cum_miles: tuple[float, ...]
    cum_seconds: tuple[float, ...]

    def __post_init__(self) -> None:
        n = len(self.points)
        if n < 2 or len(self.cum_miles) != n or len(self.cum_seconds) != n:
            raise ValueError("RoutePath needs >= 2 points with matching cumulative arrays")
        if self.cum_miles[0] != 0 or self.cum_seconds[0] != 0:
            raise ValueError("cumulative arrays must start at 0")

    @classmethod
    def from_legs(
        cls,
        points: list[LatLng],
        leg_miles: list[float],
        leg_seconds: list[float],
    ) -> RoutePath:
        """Build from per-vertex-pair distance/duration (the provider's annotations)."""
        if len(leg_miles) != len(points) - 1 or len(leg_seconds) != len(points) - 1:
            raise ValueError("need one leg per consecutive vertex pair")
        cum_m, cum_s = [0.0], [0.0]
        for d, s in zip(leg_miles, leg_seconds, strict=True):
            cum_m.append(cum_m[-1] + max(0.0, d))
            cum_s.append(cum_s[-1] + max(0.0, s))
        return cls(tuple(points), tuple(cum_m), tuple(cum_s))

    @classmethod
    def from_points_and_total_seconds(cls, points: list[LatLng], total_seconds: float) -> RoutePath:
        """Fallback when per-leg durations are absent: spread time evenly by distance."""
        legs = [haversine_mi(a, b) for a, b in pairwise(points)]
        total = sum(legs) or 1.0
        return cls.from_legs(points, legs, [total_seconds * d / total for d in legs])

    @property
    def total_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.cum_seconds[-1]

    def locate(self, mile: float) -> tuple[LatLng, float]:
        """Position and elapsed drive seconds at a distance along the route."""
        mile = min(max(mile, 0.0), self.total_miles)
        i = bisect.bisect_right(self.cum_miles, mile) - 1
        i = min(i, len(self.points) - 2)
        span = self.cum_miles[i + 1] - self.cum_miles[i]
        t = 0.0 if span <= 0 else (mile - self.cum_miles[i]) / span
        pos = lerp(self.points[i], self.points[i + 1], t)
        secs = self.cum_seconds[i] + t * (self.cum_seconds[i + 1] - self.cum_seconds[i])
        return pos, secs


@dataclass(frozen=True)
class Checkpoint:
    index: int
    position: LatLng
    mile: float  # distance from origin
    segment_miles: float  # length of its Checkpoint Segment
    elapsed_seconds: float  # drive time from departure, so ETA = departure + this


def place_checkpoints(path: RoutePath, interval_mi: float) -> list[Checkpoint]:
    if interval_mi <= 0:
        raise ValueError("interval must be positive")
    total = path.total_miles
    marks = [0.0]
    k = 1
    while k * interval_mi < total - _DEDUP_EPSILON_MI:
        marks.append(k * interval_mi)
        k += 1
    if total > 0:
        marks.append(total)

    checkpoints = []
    for i, mile in enumerate(marks):
        start = 0.0 if i == 0 else (marks[i - 1] + mile) / 2
        end = total if i == len(marks) - 1 else (mile + marks[i + 1]) / 2
        pos, secs = path.locate(mile)
        checkpoints.append(Checkpoint(i, pos, mile, end - start, secs))
    return checkpoints
