"""Turns a trip request into scored routes and a recommendation."""

import time
from dataclasses import dataclass
from datetime import UTC, datetime

from .errors import PlanningError
from .geo import LatLon, TimedPath
from .recommend import RouteScore, explain, rank
from .risk import Assessment, Risk, Weather, assess, displayed
from .routing import ROUTE_COUNT, Route, find_routes
from .weather import Forecast, get_forecasts, snap_points

ROUTE_IDS = "ABC"


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: LatLon
    eta: float  # unix time
    timezone: str
    weather: Weather
    risk: Assessment
    start_mile: float  # the stretch of road this checkpoint speaks for
    end_mile: float


def checkpoint_miles(length: float, interval: float) -> list[float]:
    """0, interval, 2 x interval, ... and always the destination."""
    miles = [i * interval for i in range(int(length // interval) + 1)]
    if length - miles[-1] > 0.5 or len(miles) == 1:
        miles.append(length)
    else:
        miles[-1] = length
    return miles


def build_checkpoints(
    path: TimedPath,
    miles: list[float],
    forecasts: list[Forecast],
    departure: float,
    load_lb: float,
) -> list[Checkpoint]:
    """Assess each checkpoint using the forecast for the moment the truck gets there."""
    checkpoints = []
    for i, (mile, forecast) in enumerate(zip(miles, forecasts)):
        point, elapsed = path.at(mile)
        eta = departure + elapsed
        weather = forecast.at(eta)
        if weather is None:
            # Never guess: a missing forecast must not look like good weather.
            raise PlanningError(
                "The weather forecast does not cover this whole trip yet. Choose an earlier departure."
            )
        checkpoints.append(
            Checkpoint(
                mile=mile,
                point=point,
                eta=eta,
                timezone=forecast.timezone,
                weather=weather,
                risk=assess(weather, load_lb),
                # Each checkpoint covers the road halfway to its neighbours.
                start_mile=(miles[i - 1] + mile) / 2 if i else 0.0,
                end_mile=(mile + miles[i + 1]) / 2 if i + 1 < len(miles) else path.length,
            )
        )
    return checkpoints


def score_route(route_id: str, checkpoints: list[Checkpoint], duration_s: float) -> RouteScore:
    miles_by_level = {level: 0.0 for level in Risk}
    for checkpoint in checkpoints:
        miles_by_level[checkpoint.risk.level] += checkpoint.end_mile - checkpoint.start_mile
    total = sum(miles_by_level.values())
    average = sum(level * miles for level, miles in miles_by_level.items()) / total
    return RouteScore(route_id, miles_by_level, average, duration_s)


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="seconds")


def _serialize_checkpoint(checkpoint: Checkpoint) -> dict:
    weather, risk = checkpoint.weather, checkpoint.risk
    return {
        "mile": round(checkpoint.mile, 1),
        "lat": round(checkpoint.point[0], 5),
        "lon": round(checkpoint.point[1], 5),
        "eta": _iso(checkpoint.eta),
        "timezone": checkpoint.timezone,
        "level": risk.level,
        "reason": risk.reason,
        "wind_mph": displayed(weather.wind_mph, "wind"),
        "gust_mph": weather.gust_mph,
        "rain_in_hr": displayed(weather.rain_in_hr, "rain"),
        "snow_in_hr": displayed(weather.snow_in_hr, "snow"),
        "wind_level": risk.wind,
        "rain_level": risk.rain,
        "snow_level": risk.snow,
    }


def _serialize_path(path: TimedPath, checkpoints: list[Checkpoint]) -> dict:
    """Geometry plus risk sections, given as index ranges into the coordinate list."""
    boundaries = [c.end_mile for c in checkpoints[:-1]]
    path = path.with_vertices_at(boundaries)
    index = {mile: i for i, mile in enumerate(path.miles)}
    segments: list[dict] = []
    start = 0
    for checkpoint, end_mile in zip(checkpoints, [*boundaries, path.length]):
        end = index[end_mile]
        if segments and segments[-1]["level"] == checkpoint.risk.level:
            segments[-1]["end"] = end
        else:
            segments.append({"level": checkpoint.risk.level, "start": start, "end": end})
        start = end
    return {
        "coordinates": [[round(lon, 5), round(lat, 5)] for lat, lon in path.points],
        "elapsed_s": [round(s) for s in path.seconds],
        "segments": segments,
    }


def _serialize_route(
    route: Route, checkpoints: list[Checkpoint], score: RouteScore, position: int, departure: float
) -> dict:
    worst = max(checkpoints, key=lambda c: c.risk.level)
    return {
        "id": score.route_id,
        "name": route.name,
        "rank": position,
        "travelable": score.travelable,
        "distance_mi": round(route.path.length, 1),
        "duration_s": round(route.path.duration),
        "arrival": _iso(departure + route.path.duration),
        "average_risk": round(score.average_risk, 1),
        "worst_level": worst.risk.level,
        "worst_reason": worst.risk.reason,
        "worst_mile": round(worst.mile, 1),
        "miles_by_level": [round(score.miles_by_level[level], 1) for level in Risk],
        "path": _serialize_path(route.path, checkpoints),
        "checkpoints": [_serialize_checkpoint(c) for c in checkpoints],
    }


def plan_trip(
    origin: LatLon, destination: LatLon, departure: float, load_lb: float, interval: int
) -> dict:
    departure = max(departure, time.time())  # "now" may be a minute old when it arrives
    route_set = find_routes(origin, destination, load_lb)
    routes = route_set.routes

    # Collect every checkpoint first, so shared stretches of road are fetched once.
    miles = [checkpoint_miles(route.path.length, interval) for route in routes]
    spots = [route.path.at(m)[0] for route, stops in zip(routes, miles) for m in stops]
    snapped = snap_points(spots)
    latest_arrival = departure + max(route.path.duration for route in routes)
    forecasts = get_forecasts(snapped, until=latest_arrival)
    in_order = iter(forecasts[location] for location in snapped)

    checkpoints = [
        build_checkpoints(route.path, stops, [next(in_order) for _ in stops], departure, load_lb)
        for route, stops in zip(routes, miles)
    ]
    scores = [
        score_route(route_id, points, route.path.duration)
        for route_id, route, points in zip(ROUTE_IDS, routes, checkpoints)
    ]
    ranked = rank(scores)
    position = {score.route_id: i + 1 for i, score in enumerate(ranked)}

    notices = []
    if not route_set.truck_aware:
        notices.append(
            "These routes come from a general driving engine, because the truck router does not "
            "cover this trip. Check bridge heights and truck restrictions before you leave."
        )
    if len(routes) < ROUTE_COUNT:
        notices.append(f"Only {len(routes)} distinct route(s) exist between these places.")

    return {
        "departure": _iso(departure),
        "load_lb": load_lb,
        "interval_mi": interval,
        "travelable": ranked[0].travelable,
        "recommended_id": ranked[0].route_id,
        "reason": explain(ranked),
        "notices": notices,
        "routes": [
            _serialize_route(route, points, score, position[score.route_id], departure)
            for route, points, score in zip(routes, checkpoints, scores)
        ],
    }
