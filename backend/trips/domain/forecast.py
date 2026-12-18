"""Hourly forecast series and picking the hour that matches an ETA."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .risk import WeatherSample


@dataclass(frozen=True)
class HourlyForecast:
    """Forecast at one place: samples[i] is valid at start + i hours (UTC)."""

    start: datetime
    samples: tuple[WeatherSample | None, ...]  # None marks a gap in the series

    def __post_init__(self) -> None:
        if self.start.tzinfo is None:
            raise ValueError("start must be timezone-aware")

    def at(self, when: datetime) -> WeatherSample | None:
        """The sample for the nearest hour, or None outside the forecast horizon."""
        if when.tzinfo is None:
            raise ValueError("when must be timezone-aware")
        hours = (when - self.start) / timedelta(hours=1)
        # Round half up. Python's round() rounds half to even, which would be
        # surprising for an ETA such as 14:30.
        idx = int(hours + 0.5) if hours >= 0 else -int(-hours + 0.5)
        if 0 <= idx < len(self.samples):
            return self.samples[idx]
        return None


def floor_hour(when: datetime) -> datetime:
    return when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
