"""Forecast grid cells: snapping points and building the Trip Corridor."""

from __future__ import annotations

import math
from collections.abc import Iterable
from itertools import pairwise

from .geo import LatLng, haversine_mi

GRID_DEG = 0.25
CORRIDOR_MI = 25.0

Cell = tuple[int, int]  # (row, col) index on the GRID_DEG lattice


def cell_of(p: LatLng, deg: float = GRID_DEG) -> Cell:
    return (math.floor(p[0] / deg), math.floor(p[1] / deg))


def cell_center(c: Cell, deg: float = GRID_DEG) -> LatLng:
    return ((c[0] + 0.5) * deg, (c[1] + 0.5) * deg)


def corridor_cells(
    routes: Iterable[Iterable[LatLng]],
    radius_mi: float = CORRIDOR_MI,
    deg: float = GRID_DEG,
    sample_every_mi: float = 5.0,
) -> list[Cell]:
    """Grid cells whose centre lies within radius_mi of some route.

    Routes are resampled to about one point every sample_every_mi, so long
    straight legs with few vertices are still covered.
    """
    samples: list[LatLng] = []
    for route in routes:
        pts = list(route)
        for a, b in pairwise(pts):
            d = haversine_mi(a, b)
            n = max(1, math.ceil(d / sample_every_mi))
            samples.extend(
                (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)
            )
        if pts:
            samples.append(pts[-1])

    lat_span = radius_mi / 69.0
    cells: set[Cell] = set()
    for p in samples:
        lng_span = lat_span / max(0.2, math.cos(math.radians(p[0])))
        r0, c0 = cell_of((p[0] - lat_span, p[1] - lng_span), deg)
        r1, c1 = cell_of((p[0] + lat_span, p[1] + lng_span), deg)
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                cell = (r, c)
                if cell in cells:
                    continue
                if haversine_mi(p, cell_center(cell, deg)) <= radius_mi:
                    cells.add(cell)
    return sorted(cells)
