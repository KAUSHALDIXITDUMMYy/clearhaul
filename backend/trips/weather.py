"""Hourly forecasts from Open-Meteo, cached per location."""

import logging
import math
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlanningError, UpstreamError
from .geo import LatLon
from .http import WEATHER_TIMEOUT, session
from .risk import Weather

logger = logging.getLogger(__name__)

HOUR = 3600
FORECAST_DAY_TIERS = (4, 8, 16)  # a few fixed lengths, so cache entries get shared
LOCATIONS_PER_REQUEST = 50
CACHE_SECONDS = 30 * 60
VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")

# Open-Meteo's free tier allows 600 locations a minute, so one trip stays well below it.
MAX_CHECKPOINT_LOCATIONS = 300
SNAP_STEPS_DEG = (0.05, 0.1, 0.2, 0.3, 0.5)


@dataclass(frozen=True)
class Forecast:
    start: int  # unix time of the first hour
    timezone: str
    wind: list[float | None]
    gust: list[float | None]
    rain: list[float | None]
    snow: list[float | None]

    def at(self, timestamp: float) -> Weather | None:
        """Conditions at a moment, or None outside the forecast.

        Wind is an instantaneous reading, so it is interpolated between hours.
        Rain and snow are totals for the hour *before* each stamp, so the total
        that covers this moment is the one at the next stamp.

        Readings keep their precision, because rounding 1.004 in/hr of rain to 1.00
        would hide a No Travel reading. Rounding to 6 decimals only removes
        floating-point noise.
        """
        position = (timestamp - self.start) / HOUR
        i = math.floor(position)
        if i < 0 or i + 1 >= len(self.wind):
            return None
        needed = (self.wind[i], self.wind[i + 1], self.rain[i + 1], self.snow[i + 1])
        if any(value is None for value in needed):
            return None
        t = position - i
        wind = self.wind[i] + (self.wind[i + 1] - self.wind[i]) * t
        gusts = [g for g in (self.gust[i], self.gust[i + 1]) if g is not None]
        return Weather(
            wind_mph=round(wind, 6),
            gust_mph=round(max([wind, *gusts]), 1),
            rain_in_hr=round(self.rain[i + 1], 6),
            snow_in_hr=round(self.snow[i + 1], 6),
        )


def snap_points(points: list[LatLon]) -> list[LatLon]:
    """Round points to a grid fine enough for accuracy and coarse enough for the quota.

    0.05 degrees is about 3 miles, finer than the forecast models. Coarser steps are
    only used by very long trips sampled every 10 miles.
    """
    for step in SNAP_STEPS_DEG:
        snapped = [(round(round(a / step) * step, 3), round(round(b / step) * step, 3)) for a, b in points]
        if len(set(snapped)) <= MAX_CHECKPOINT_LOCATIONS:
            break
    return snapped


def _add(a: list, b: list) -> list:
    return [None if x is None or y is None else x + y for x, y in zip(a, b)]


def _parse(entry: dict) -> Forecast:
    hourly = entry["hourly"]
    return Forecast(
        start=hourly["time"][0],
        timezone=entry["timezone"],
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        rain=_add(hourly["rain"], hourly["showers"]),
        snow=hourly["snowfall"],
    )


def _request(locations: list[LatLon], days: int) -> list[Forecast]:
    params = {
        "latitude": ",".join(str(lat) for lat, _ in locations),
        "longitude": ",".join(str(lon) for _, lon in locations),
        "hourly": ",".join(VARIABLES),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "auto",
        "forecast_days": days,
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    try:
        response = session.get(f"{settings.OPEN_METEO_URL}/v1/forecast", params=params, timeout=WEATHER_TIMEOUT)
        if response.status_code == 429:
            raise UpstreamError("The weather service is at its request limit. Please try again in a minute.")
        response.raise_for_status()
        data = response.json()
        return [_parse(entry) for entry in (data if isinstance(data, list) else [data])]
    except (requests.RequestException, ValueError, KeyError) as exc:
        # The exception text can hold the request URL, which may carry the API key.
        logger.warning("Open-Meteo request failed: %s", type(exc).__name__)
        raise UpstreamError("The weather service is not responding. Please try again in a minute.") from exc


def get_forecasts(locations: Iterable[LatLon], until: float) -> dict[LatLon, Forecast]:
    """Forecasts covering now to `until`, for each distinct location."""
    # One spare day: forecasts start at local midnight, not at the current hour.
    days_needed = math.ceil((until - time.time()) / (24 * HOUR)) + 1
    days = next((tier for tier in FORECAST_DAY_TIERS if tier >= days_needed), None)
    if days is None:
        raise PlanningError("This trip runs past the 16-day weather forecast. Choose an earlier departure.")

    keys = {f"wx:{days}:{lat}:{lon}": (lat, lon) for lat, lon in set(locations)}
    found = {keys[key]: forecast for key, forecast in cache.get_many(keys).items()}
    missing = [location for location in keys.values() if location not in found]
    batches = [
        missing[i : i + LOCATIONS_PER_REQUEST] for i in range(0, len(missing), LOCATIONS_PER_REQUEST)
    ]
    if batches:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch, forecasts in zip(batches, pool.map(lambda b: _request(b, days), batches)):
                found.update(zip(batch, forecasts))
        cache.set_many(
            {f"wx:{days}:{lat}:{lon}": found[(lat, lon)] for lat, lon in missing}, CACHE_SECONDS
        )
    return found
