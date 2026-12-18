from datetime import UTC, datetime, timedelta

import pytest

from trips.domain.forecast import HourlyForecast
from trips.domain.risk import WeatherSample

T0 = datetime(2026, 12, 18, 12, tzinfo=UTC)


def forecast(hours=4):
    return HourlyForecast(T0, tuple(WeatherSample(float(i), 0, 0, 0) for i in range(hours)))


@pytest.mark.parametrize(
    ("offset_min", "expected_hour"),
    [(0, 0), (29, 0), (30, 1), (89, 1), (90, 2), (-29, 0)],
)
def test_nearest_hour_rounds_half_up(offset_min, expected_hour):
    s = forecast().at(T0 + timedelta(minutes=offset_min))
    assert s.wind_mph == expected_hour


def test_outside_horizon_is_none():
    f = forecast(hours=4)
    assert f.at(T0 + timedelta(hours=3, minutes=31)) is None
    assert f.at(T0 - timedelta(minutes=31)) is None


def test_requires_aware_datetimes():
    with pytest.raises(ValueError):
        forecast().at(datetime(2026, 12, 18, 12))
