import pytest

from trips.domain.detours import detour_via_points, is_distinct, overlap_ratio
from trips.domain.geo import haversine_mi
from trips.domain.grid import cell_center, cell_of, corridor_cells


def test_haversine_known_distance():
    # Chicago to Indianapolis, about 165 mi as the crow flies
    assert haversine_mi((41.8781, -87.6298), (39.7684, -86.1581)) == pytest.approx(165, abs=3)


def test_corridor_covers_route_within_radius():
    route = [(40.0, -100.0), (40.0, -98.0)]  # about 106 mi east–west
    cells = corridor_cells([route], radius_mi=25)
    centers = [cell_center(c) for c in cells]
    on_route = [(40.0, -100 + k / 50) for k in range(101)]
    assert all(min(haversine_mi(c, p) for p in on_route) <= 25.01 for c in centers)
    assert cell_of((40.0, -99.0)) in cells  # on the route
    assert cell_of((40.87, -99.0)) not in cells  # about 60 mi north


def test_corridor_dedupes_cells_across_routes():
    r = [(40.0, -100.0), (40.0, -99.0)]
    assert corridor_cells([r, r]) == corridor_cells([r])


def test_detour_via_points_are_offset_either_side():
    o, d = (40.0, -100.0), (40.0, -90.0)
    left, right = detour_via_points(o, d, fraction=0.12)
    trip = haversine_mi(o, d)
    mid = (40.0, -95.0)
    assert haversine_mi(left, mid) == pytest.approx(0.12 * trip, rel=0.05)
    assert haversine_mi(right, mid) == pytest.approx(0.12 * trip, rel=0.05)
    assert left[0] > 40 > right[0]  # one north, one south of an east–west trip


def test_overlap_detects_duplicate_and_distinct_routes():
    base = [(40.0, -100.0 + k * 0.1) for k in range(101)]
    same = [(40.001, lng) for _, lng in base]
    far = [(41.0, lng) for _, lng in base]
    assert overlap_ratio(same, base) == pytest.approx(1.0)
    assert overlap_ratio(far, base) == 0.0
    assert not is_distinct(same, [base])
    assert is_distinct(far, [base])


def test_simplify_drops_collinear_points_keeps_corners():
    from trips.domain.geo import simplify

    line = [(0.0, k / 100) for k in range(101)] + [(k / 100, 1.0) for k in range(1, 101)]
    out = simplify(line)
    assert out == [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
