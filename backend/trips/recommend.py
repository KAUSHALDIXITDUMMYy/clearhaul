"""Ranks routes in the preference order given by the brief."""

from collections.abc import Callable
from dataclasses import dataclass

from .risk import Risk


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    miles_by_level: dict[Risk, float]
    average_risk: float  # distance-weighted, 0 (Low) to 4 (No travel)
    duration_s: float

    @property
    def travelable(self) -> bool:
        return self.miles_by_level[Risk.NO_TRAVEL] == 0


def _duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


def _miles(level: Risk) -> Callable[[RouteScore], float]:
    return lambda score: round(score.miles_by_level[level], 1)


# No Travel miles come before the brief's four criteria: a road that must not be
# driven is worse than any number of Severe miles. Average risk is compared to one
# decimal, as displayed, so a 0.01 difference cannot outweigh hours of driving.
CRITERIA: tuple[tuple[Callable[[RouteScore], float], Callable[[RouteScore], str], str], ...] = (
    (_miles(Risk.NO_TRAVEL), lambda s: f"{s.miles_by_level[Risk.NO_TRAVEL]:.0f} mi", "fewest No travel miles"),
    (_miles(Risk.SEVERE), lambda s: f"{s.miles_by_level[Risk.SEVERE]:.0f} mi", "fewest Severe miles"),
    (_miles(Risk.HIGH), lambda s: f"{s.miles_by_level[Risk.HIGH]:.0f} mi", "fewest High miles"),
    (lambda s: round(s.average_risk, 1), lambda s: f"{s.average_risk:.1f}", "lowest average risk"),
    (lambda s: round(s.duration_s / 60), lambda s: _duration(s.duration_s), "shortest travel time"),
)


def rank(scores: list[RouteScore]) -> list[RouteScore]:
    return sorted(scores, key=lambda score: tuple(value(score) for value, _, _ in CRITERIA))


def explain(ranked: list[RouteScore]) -> str:
    """Why the first route beat the runner-up: the first criterion where they differ."""
    if len(ranked) < 2:
        return "It is the only route available."
    best, second = ranked[:2]
    for position, (value, text, label) in enumerate(CRITERIA):
        if value(best) != value(second):
            prefix = "Weather risk is about equal, so it wins on" if position == 4 else "It has the"
            return f"{prefix} {label}: {text(best)}, against {text(second)} on route {second.route_id}."
    return f"It ties with route {second.route_id} on both weather and time."
