import pytest

from trips.domain.risk import (
    RiskLevel as R,
)
from trips.domain.risk import (
    WeatherSample,
    classify,
    loaded_wind_level,
    rain_level,
    snow_level,
    wind_level,
)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, R.LOW),
        (24.9, R.LOW),
        (25, R.MODERATE),
        (34.9, R.MODERATE),
        (35, R.HIGH),
        (44.9, R.HIGH),
        (45, R.SEVERE),
        (54.9, R.SEVERE),
        (55, R.NO_TRAVEL),
        (80, R.NO_TRAVEL),
    ],
)
def test_wind_bands_include_lower_bound(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, R.LOW),
        (0.099, R.LOW),
        (0.10, R.MODERATE),
        (0.249, R.MODERATE),
        (0.25, R.HIGH),  # overlapping edge goes to the higher band
        (0.499, R.HIGH),
        (0.50, R.SEVERE),
        (1.00, R.SEVERE),  # No Travel is strictly > 1.00
        (1.001, R.NO_TRAVEL),
    ],
)
def test_rain_bands(in_hr, expected):
    assert rain_level(in_hr) == expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0, R.LOW),
        (0.49, R.LOW),
        (0.5, R.MODERATE),
        (0.99, R.MODERATE),
        (1.0, R.HIGH),
        (1.99, R.HIGH),
        (2.0, R.SEVERE),
        (3.0, R.SEVERE),
        (3.01, R.NO_TRAVEL),
    ],
)
def test_snow_bands(in_hr, expected):
    assert snow_level(in_hr) == expected


@pytest.mark.parametrize(
    ("mph", "load", "expected"),
    [
        # >= 55 mph: No Travel for any load
        (55, 0, R.NO_TRAVEL),
        (60, 5_000, R.NO_TRAVEL),
        # 45–54 mph: No Travel only when load is strictly above 30,000
        (45, 30_000, R.SEVERE),
        (45, 30_001, R.NO_TRAVEL),
        (54.9, 45_000, R.NO_TRAVEL),
        # 35–44 mph: Severe only when load is strictly above 40,000
        (35, 40_000, R.HIGH),
        (35, 40_001, R.SEVERE),
        (44.9, 80_000, R.SEVERE),
        (40, 35_000, R.HIGH),  # between the two load thresholds: no change
        # Load never affects calmer wind
        (34.9, 80_000, R.MODERATE),
        (10, 80_000, R.LOW),
    ],
)
def test_load_rules(mph, load, expected):
    assert loaded_wind_level(mph, load) == expected


def sample(wind=0.0, rain=0.0, snow=0.0, gust=0.0):
    return WeatherSample(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)


def test_checkpoint_risk_is_worst_condition():
    risk = classify(sample(wind=30, rain=0.3, snow=0.6), load_lb=10_000)
    assert (risk.wind, risk.rain, risk.snow) == (R.MODERATE, R.HIGH, R.MODERATE)
    assert risk.level == R.HIGH


def test_conditions_do_not_combine_upward():
    # Two Moderates stay Moderate: the worst one wins, nothing adds up.
    assert classify(sample(wind=30, rain=0.2), 0).level == R.MODERATE


def test_load_rules_do_not_touch_rain_or_snow():
    risk = classify(sample(rain=0.3, snow=1.5), load_lb=80_000)
    assert (risk.rain, risk.snow) == (R.HIGH, R.HIGH)


def test_gust_is_informational_only():
    assert classify(sample(wind=10, gust=70), 80_000).level == R.LOW


def test_loaded_wind_drives_checkpoint_risk():
    assert classify(sample(wind=47, rain=0.3), 35_000).level == R.NO_TRAVEL
