"""Weather risk rules: the single source of truth for thresholds and load rules."""

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").capitalize()


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Assessment:
    level: Risk
    wind: Risk
    rain: Risk
    snow: Risk
    reason: str


# Lower bounds of Moderate, High, Severe and No Travel.
THRESHOLDS = {
    "wind": (25.0, 35.0, 45.0, 55.0),
    "rain": (0.10, 0.25, 0.50, 1.00),
    "snow": (0.5, 1.0, 2.0, 3.0),
}
HEAVY_LOAD_LB = 30_000  # above this, 45-54 mph wind becomes No Travel
VERY_HEAVY_LOAD_LB = 40_000  # above this, 35-44 mph wind becomes Severe


def _band(value: float, condition: str) -> Risk:
    """Bands include their lower bound (0.25 in/hr of rain is High).

    The one exception comes from the rules table: No Travel starts *at* 55 mph
    for wind, but only *above* 1.00 in/hr of rain and 3.0 in/hr of snow.
    """
    *lower, top = THRESHOLDS[condition]
    if value > top or (condition == "wind" and value == top):
        return Risk.NO_TRAVEL
    return Risk(sum(value >= bound for bound in lower))


def wind_risk(wind_mph: float, load_lb: float) -> Risk:
    base = _band(wind_mph, "wind")
    if base == Risk.SEVERE and load_lb > HEAVY_LOAD_LB:
        return Risk.NO_TRAVEL
    if base == Risk.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return Risk.SEVERE
    return base


def assess(weather: Weather, load_lb: float) -> Assessment:
    """Overall risk is the worst single condition; conditions do not add up."""
    wind = wind_risk(weather.wind_mph, load_lb)
    rain = _band(weather.rain_in_hr, "rain")
    snow = _band(weather.snow_in_hr, "snow")
    level = max(wind, rain, snow)

    if level == Risk.LOW:
        reason = "No weather concerns"
    else:
        parts = []
        if wind == level:
            text = f"{weather.wind_mph:.1f} mph wind"
            if wind > _band(weather.wind_mph, "wind"):
                text += f" with a {load_lb:,.0f} lb load"
            parts.append(text)
        if snow == level:
            parts.append(f"{weather.snow_in_hr:.1f} in/hr snow")
        if rain == level:
            parts.append(f"{weather.rain_in_hr:.2f} in/hr rain")
        reason = " and ".join(parts)
    return Assessment(level, wind, rain, snow, reason)


def _fraction(value: float, condition: str) -> float:
    """Position of a value on the 0-4 risk scale, linear inside each band."""
    lower = 0.0
    for band, upper in enumerate(THRESHOLDS[condition]):
        if value < upper:
            return band + (value - lower) / (upper - lower)
        lower = upper
    return 4.0


def intensity(weather: Weather, load_lb: float) -> float:
    """Continuous form of `assess`, used to shade the heatmap smoothly.

    The whole-number part matches the assessed level, so heatmap colours and
    checkpoint badges always agree.
    """
    wind = _fraction(weather.wind_mph, "wind")
    bump = wind_risk(weather.wind_mph, load_lb) - _band(weather.wind_mph, "wind")
    return max(
        min(4.0, wind + bump),
        _fraction(weather.rain_in_hr, "rain"),
        _fraction(weather.snow_in_hr, "snow"),
    )
