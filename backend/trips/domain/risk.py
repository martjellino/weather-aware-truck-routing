"""Risk Level classification: threshold table + Load Rules.

Each band includes its lower bound. Where the spec's table overlaps
(e.g. rain 0.25 is both "0.10–0.25" and "0.25–0.50") the value goes to the
higher band; the Severe band's upper edge is inclusive because No Travel is
written as a strict ">" (rain >1.00, snow >3.0).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class WeatherSample:
    """Weather at one place and hour. Imperial units."""

    wind_mph: float  # sustained 10 m wind: drives classification
    gust_mph: float  # informational only
    rain_in_hr: float
    snow_in_hr: float  # fresh snow depth per hour


@dataclass(frozen=True)
class CheckpointRisk:
    level: RiskLevel
    wind: RiskLevel  # after Load Rules
    rain: RiskLevel
    snow: RiskLevel


# Heavy load thresholds (lb), compared strictly: "> 30,000 lb".
NO_TRAVEL_LOAD_LB = 30_000
SEVERE_LOAD_LB = 40_000


def wind_level(mph: float) -> RiskLevel:
    if mph < 25:
        return RiskLevel.LOW
    if mph < 35:
        return RiskLevel.MODERATE
    if mph < 45:
        return RiskLevel.HIGH
    if mph < 55:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def rain_level(in_hr: float) -> RiskLevel:
    if in_hr < 0.10:
        return RiskLevel.LOW
    if in_hr < 0.25:
        return RiskLevel.MODERATE
    if in_hr < 0.50:
        return RiskLevel.HIGH
    if in_hr <= 1.00:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def snow_level(in_hr: float) -> RiskLevel:
    if in_hr < 0.5:
        return RiskLevel.LOW
    if in_hr < 1.0:
        return RiskLevel.MODERATE
    if in_hr < 2.0:
        return RiskLevel.HIGH
    if in_hr <= 3.0:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def loaded_wind_level(mph: float, load_lb: float) -> RiskLevel:
    """Wind Condition Level after Load Rules. Load Rules only ever raise it."""
    base = wind_level(mph)
    if base == RiskLevel.SEVERE and load_lb > NO_TRAVEL_LOAD_LB:
        return RiskLevel.NO_TRAVEL
    if base == RiskLevel.HIGH and load_lb > SEVERE_LOAD_LB:
        return RiskLevel.SEVERE
    return base


def classify(sample: WeatherSample, load_lb: float) -> CheckpointRisk:
    """Checkpoint Risk = worst Condition Level, after Load Rules."""
    wind = loaded_wind_level(sample.wind_mph, load_lb)
    rain = rain_level(sample.rain_in_hr)
    snow = snow_level(sample.snow_in_hr)
    return CheckpointRisk(level=max(wind, rain, snow), wind=wind, rain=rain, snow=snow)
