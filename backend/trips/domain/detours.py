"""Forced via-point detours, used when the provider returns fewer than three
Route Options (see docs/adr/0001)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise

from .checkpoints import RoutePath
from .geo import LatLng, haversine_mi
from .grid import cell_of

DETOUR_OFFSET_FRACTION = 0.12
# Tried in order until three Route Options exist. A via-point can land on a
# dead-end road, so a later offset is the fallback.
DETOUR_OFFSET_FRACTIONS = (0.12, 0.20, 0.06)
NEAR_MI = 2.0
MAX_OVERLAP = 0.8
# A forced detour must still be a plausible trip:
MAX_DETOUR_TIME_RATIO = 1.5  # vs the fastest provider route
MAX_BACKTRACK_FRACTION = 0.015  # share of its length that doubles back on itself
MIN_BACKTRACK_ALLOWANCE_MI = 5.0


def detour_via_points(
    origin: LatLng, destination: LatLng, fraction: float = DETOUR_OFFSET_FRACTION
) -> list[LatLng]:
    """Two candidate via-points: the straight-line midpoint pushed sideways by
    ±fraction of the trip distance, one to the left and one to the right."""
    mid_lat = (origin[0] + destination[0]) / 2
    kx = math.cos(math.radians(mid_lat))  # shrink longitude so the axes are locally equal
    dx = (destination[1] - origin[1]) * kx
    dy = destination[0] - origin[0]
    length = math.hypot(dx, dy)
    if length == 0:
        return []
    nx, ny = -dy / length, dx / length  # unit normal, in local equal-axis degrees
    offset = fraction * length
    mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    return [(mid[0] + s * ny * offset, mid[1] + s * nx * offset / kx) for s in (1, -1)]


def overlap_ratio(
    candidate: Sequence[LatLng], existing: Sequence[LatLng], near_mi: float = NEAR_MI
) -> float:
    """Share of the candidate's vertices lying within about near_mi of the existing route.

    The existing route goes into a hash grid of about near_mi cells, so the
    check costs O(n + m) instead of O(n * m).
    """
    if not candidate or not existing:
        return 0.0
    deg = near_mi / 69.0
    occupied = {cell_of(p, deg) for p in _densify(existing, near_mi)}
    near = 0
    for p in candidate:
        r, c = cell_of(p, deg)
        if any((r + dr, c + dc) in occupied for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
            near += 1
    return near / len(candidate)


def _densify(points: Sequence[LatLng], step_mi: float) -> list[LatLng]:
    out: list[LatLng] = []
    for a, b in pairwise(points):
        n = max(1, math.ceil(haversine_mi(a, b) / step_mi))
        out.extend((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n))
    out.append(points[-1])
    return out


def is_distinct(candidate: Sequence[LatLng], existing_routes: Sequence[Sequence[LatLng]]) -> bool:
    return all(overlap_ratio(candidate, r) <= MAX_OVERLAP for r in existing_routes)


def backtrack_miles(path: RoutePath, step_mi: float = 1.0, min_gap_mi: float = 5.0) -> float:
    """Miles of the route that come back within about step_mi of a point passed
    at least min_gap_mi earlier along it. Spurs and U-turns into a dead end
    (the typical failure of a via-point detour) score high; normal routes ~0."""
    deg = step_mi / 69.0
    first_seen: dict[tuple[int, int], float] = {}
    back = 0.0
    mile = 0.0
    while mile <= path.total_miles:
        pos, _ = path.locate(mile)
        r, c = cell_of(pos, deg)
        if any(
            mile - first_seen.get((r + dr, c + dc), mile) >= min_gap_mi
            for dr in (-1, 0, 1)
            for dc in (-1, 0, 1)
        ):
            back += step_mi
        first_seen.setdefault((r, c), mile)
        mile += step_mi
    return back


def is_plausible_detour(candidate: RoutePath, fastest: RoutePath) -> bool:
    """Reject detours that are much slower than the fastest route, or that
    double back on themselves (a via-point snapped onto a dead-end road)."""
    if fastest.total_seconds > 0 and (
        candidate.total_seconds > MAX_DETOUR_TIME_RATIO * fastest.total_seconds
    ):
        return False
    allowance = max(MIN_BACKTRACK_ALLOWANCE_MI, MAX_BACKTRACK_FRACTION * candidate.total_miles)
    return backtrack_miles(candidate) <= allowance
