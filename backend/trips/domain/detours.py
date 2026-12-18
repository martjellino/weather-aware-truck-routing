"""Forced via-point detours, used when the provider returns fewer than three
Route Options (see docs/adr/0001)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise

from .geo import LatLng, haversine_mi
from .grid import cell_of

DETOUR_OFFSET_FRACTION = 0.12
NEAR_MI = 2.0
MAX_OVERLAP = 0.8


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
