import pytest

from trips.domain.checkpoints import RoutePath, place_checkpoints


def straight_path(total_miles: float, total_seconds: float, n_legs: int = 7) -> RoutePath:
    """A route of uneven legs with a constant speed. Positions are dummy values."""
    weights = [1 + (i % 3) for i in range(n_legs)]
    w = sum(weights)
    legs = [total_miles * x / w for x in weights]
    secs = [total_seconds * x / w for x in weights]
    points = [(0.0, float(i)) for i in range(n_legs + 1)]
    return RoutePath.from_legs(points, legs, secs)


def test_checkpoints_at_origin_every_interval_and_destination():
    cps = place_checkpoints(straight_path(60, 3600), 25)
    assert [c.mile for c in cps] == pytest.approx([0, 25, 50, 60])


def test_segments_tile_the_route_exactly():
    path = straight_path(137.3, 9000)
    for interval in (10, 25, 50):
        cps = place_checkpoints(path, interval)
        assert sum(c.segment_miles for c in cps) == pytest.approx(137.3)


def test_segment_lengths_are_midpoint_to_midpoint():
    cps = place_checkpoints(straight_path(60, 3600), 25)
    # marks 0,25,50,60 -> [0,12.5],[12.5,37.5],[37.5,55],[55,60]
    assert [c.segment_miles for c in cps] == pytest.approx([12.5, 25, 17.5, 5])


def test_no_duplicate_destination_when_route_is_exact_multiple():
    cps = place_checkpoints(straight_path(50, 3600), 25)
    assert [c.mile for c in cps] == pytest.approx([0, 25, 50])


def test_route_shorter_than_interval_has_origin_and_destination():
    cps = place_checkpoints(straight_path(8, 600), 25)
    assert [c.mile for c in cps] == pytest.approx([0, 8])
    assert [c.segment_miles for c in cps] == pytest.approx([4, 4])


def test_eta_interpolates_drive_time():
    # Uneven legs at constant speed, so elapsed time is proportional to distance.
    cps = place_checkpoints(straight_path(100, 7200), 25)
    assert [c.elapsed_seconds for c in cps] == pytest.approx([0, 1800, 3600, 5400, 7200])


def test_eta_follows_leg_durations_not_distance():
    # Leg 1: 50 mi in 1 h. Leg 2: 50 mi in 2 h (a slow road).
    path = RoutePath.from_legs([(0, 0), (0, 1), (0, 2)], [50, 50], [3600, 7200])
    cps = place_checkpoints(path, 25)
    assert [c.elapsed_seconds for c in cps] == pytest.approx([0, 1800, 3600, 7200, 10800])


def test_position_interpolates_between_vertices():
    path = RoutePath.from_legs([(0, 0), (0, 10)], [100], [3600])
    assert path.locate(25)[0] == pytest.approx((0, 2.5))


def test_rejects_bad_interval():
    with pytest.raises(ValueError):
        place_checkpoints(straight_path(10, 100), 0)
