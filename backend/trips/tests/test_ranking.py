import pytest

from trips.domain.ranking import ScoredSegment, recommend, summarize
from trips.domain.risk import RiskLevel as R


def route(levels_miles, duration=3600):
    segs = [ScoredSegment(m, lvl) for lvl, m in levels_miles]
    return summarize(segs, duration, sum(m for _, m in levels_miles))


def test_summary_sums_risk_miles_and_mile_weighted_average():
    s = route([(R.LOW, 30), (R.HIGH, 10), (R.SEVERE, 10)])
    assert s.risk_miles[R.HIGH] == 10
    assert s.risk_miles[R.MODERATE] == 0
    # (0*30 + 2*10 + 3*10) / 50
    assert s.average_risk == pytest.approx(1.0)
    assert s.worst_level == R.SEVERE


def test_no_data_segments_excluded_from_average():
    s = route([(R.HIGH, 10), (None, 40)])
    assert s.average_risk == pytest.approx(2.0)
    assert s.no_data_miles == 40


def test_all_no_data_ranks_last_on_average():
    a = route([(None, 50)])
    b = route([(R.MODERATE, 50)])
    assert recommend([a, b]).recommended == 1


def test_no_travel_miles_rank_first():
    a = route([(R.NO_TRAVEL, 1), (R.LOW, 99)])
    b = route([(R.SEVERE, 50), (R.LOW, 50)])
    assert recommend([a, b]).recommended == 1


def test_severe_beats_high_beats_average_beats_time():
    fewer_severe = route([(R.SEVERE, 5), (R.HIGH, 80)], duration=9000)
    more_severe = route([(R.SEVERE, 10), (R.LOW, 90)], duration=1000)
    assert recommend([more_severe, fewer_severe]).recommended == 1

    fewer_high = route([(R.HIGH, 5), (R.MODERATE, 95)], duration=9000)
    more_high = route([(R.HIGH, 10), (R.LOW, 90)], duration=1000)
    assert recommend([more_high, fewer_high]).recommended == 1

    lower_avg = route([(R.LOW, 90), (R.MODERATE, 10)], duration=9000)
    higher_avg = route([(R.MODERATE, 100)], duration=1000)
    assert recommend([higher_avg, lower_avg]).recommended == 1

    faster = route([(R.LOW, 100)], duration=1000)
    slower = route([(R.LOW, 100)], duration=2000)
    assert recommend([slower, faster]).recommended == 1


def test_full_tie_keeps_provider_order():
    a, b = route([(R.LOW, 100)]), route([(R.LOW, 100)])
    assert recommend([a, b]).order == [0, 1]


def test_float_noise_does_not_break_ties():
    a = route([(R.HIGH, 0.1 + 0.2), (R.LOW, 10)], duration=2000)
    b = route([(R.HIGH, 0.3), (R.LOW, 10)], duration=1000)
    assert recommend([a, b]).recommended == 1


def test_no_safe_route_when_every_route_has_no_travel():
    a = route([(R.NO_TRAVEL, 5), (R.LOW, 95)])
    b = route([(R.NO_TRAVEL, 1), (R.LOW, 99)])
    rec = recommend([a, b])
    assert rec.no_safe_route
    assert rec.recommended == 1


def test_safe_route_exists():
    a = route([(R.NO_TRAVEL, 5)])
    b = route([(R.SEVERE, 5)])
    assert not recommend([a, b]).no_safe_route
