"""Small spherical geometry helpers. Points are (lat, lng) in degrees."""

from __future__ import annotations

import math

EARTH_RADIUS_MI = 3958.8
METERS_PER_MILE = 1609.344

LatLng = tuple[float, float]


def haversine_mi(a: LatLng, b: LatLng) -> float:
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)
    dlat, dlng = lat2 - lat1, lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(min(1.0, h)))


def lerp(a: LatLng, b: LatLng, t: float) -> LatLng:
    """Linear interpolation; fine for the short spans between route vertices."""
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def simplify(points: list[LatLng], tolerance_deg: float = 0.0005) -> list[LatLng]:
    """Douglas–Peucker simplification, used to shrink polylines before sending
    them to the client. A tolerance of 0.0005° is about 55 m."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    tol2 = tolerance_deg**2
    while stack:
        i, j = stack.pop()
        (ay, ax), (by, bx) = points[i], points[j]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best, best_k = -1.0, -1
        for k in range(i + 1, j):
            py, px = points[k]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d2 > best:
                best, best_k = d2, k
        if best > tol2:
            keep[best_k] = True
            stack.extend(((i, best_k), (best_k, j)))
    return [p for p, k in zip(points, keep, strict=True) if k]
