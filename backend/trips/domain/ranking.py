"""Route summaries and choosing the Recommended Route."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .risk import RiskLevel


@dataclass(frozen=True)
class ScoredSegment:
    """A Checkpoint Segment with its Checkpoint Risk, or None when there is no forecast."""

    miles: float
    level: RiskLevel | None


@dataclass(frozen=True)
class RouteSummary:
    risk_miles: dict[RiskLevel, float]  # every level present, 0.0 when absent
    no_data_miles: float
    average_risk: float | None  # None when no Checkpoint has a forecast
    duration_seconds: float
    distance_miles: float
    worst_level: RiskLevel | None

    def ranking_key(self) -> tuple[float, ...]:
        # Round so float noise in summed segment lengths can't flip a tie.
        # Ties that survive every key keep the provider's order (stable sort).
        return (
            round(self.risk_miles[RiskLevel.NO_TRAVEL], 3),
            round(self.risk_miles[RiskLevel.SEVERE], 3),
            round(self.risk_miles[RiskLevel.HIGH], 3),
            math.inf if self.average_risk is None else round(self.average_risk, 6),
            self.duration_seconds,
        )


def summarize(
    segments: Sequence[ScoredSegment], duration_seconds: float, distance_miles: float
) -> RouteSummary:
    risk_miles = {level: 0.0 for level in RiskLevel}
    no_data = 0.0
    weighted = 0.0
    for seg in segments:
        if seg.level is None:
            no_data += seg.miles
            continue
        risk_miles[seg.level] += seg.miles
        weighted += int(seg.level) * seg.miles
    scored_miles = sum(risk_miles.values())
    levels = [s.level for s in segments if s.level is not None]
    return RouteSummary(
        risk_miles=risk_miles,
        no_data_miles=no_data,
        average_risk=weighted / scored_miles if scored_miles > 0 else None,
        duration_seconds=duration_seconds,
        distance_miles=distance_miles,
        worst_level=max(levels) if levels else None,
    )


@dataclass(frozen=True)
class Recommendation:
    order: list[int]  # route indices, best first
    recommended: int
    no_safe_route: bool


def recommend(summaries: Sequence[RouteSummary]) -> Recommendation:
    if not summaries:
        raise ValueError("no routes to rank")
    order = sorted(range(len(summaries)), key=lambda i: summaries[i].ranking_key())
    no_safe = all(s.risk_miles[RiskLevel.NO_TRAVEL] > 0 for s in summaries)
    return Recommendation(order=order, recommended=order[0], no_safe_route=no_safe)
