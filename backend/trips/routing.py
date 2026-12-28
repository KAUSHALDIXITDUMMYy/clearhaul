"""Three distinct route options from public routing engines.

Valhalla's truck profile is the main engine. OSRM (car profile) takes over when a
trip is longer than the public Valhalla server allows, or when it is down.
"""

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlanningError, UpstreamError
from .geo import (
    LatLon,
    TimedPath,
    backtrack_share,
    decode_polyline,
    difference,
    haversine,
    offset_midpoint,
)
from .http import TIMEOUT, session

logger = logging.getLogger(__name__)

ROUTE_COUNT = 3
MIN_DIFFERENCE = 0.15  # an option must use different roads for 15% of its length
LAST_RESORT_DIFFERENCE = 0.03
MAX_BACKTRACK = 0.03
MAX_DETOUR = 1.6  # relative to the fastest option's driving time
SIMPLIFY_MI = 0.015
# Sideways via-point offsets, tried one round at a time until there are three options.
DETOUR_ROUNDS = ((-0.15, 0.15, -0.3, 0.3), (-0.08, 0.08, -0.45, 0.45))

EMPTY_TRUCK_LB = 35_000  # typical tractor plus empty 53 ft trailer
LB_PER_TONNE = 2204.62
VALHALLA_MAX_MI = 925  # public server limit is 1,500 km in a straight line
VALHALLA_NO_ROUTE_CODES = {170, 171, 442}
CACHE_SECONDS = 6 * 3600


@dataclass(frozen=True)
class Route:
    path: TimedPath
    road_miles: dict[str, float]
    name: str = ""


@dataclass(frozen=True)
class RouteSet:
    routes: list[Route]
    truck_aware: bool


class EngineUnavailable(Exception):
    """This engine cannot answer; another one might."""


@dataclass(frozen=True)
class _Step:
    points: list[LatLon]
    miles: float
    seconds: float
    roads: list[str]


def _build_route(steps: list[_Step]) -> Route:
    """Join steps into one path, spreading each step's time evenly over its length."""
    points, miles, seconds = [steps[0].points[0]], [0.0], [0.0]
    road_miles: Counter[str] = Counter()
    for step in steps:
        if step.roads:
            # Prefer a highway number ("I-45") to a local name for the same road.
            numbered = (road for road in step.roads if "-" in road and road[-1].isdigit())
            road_miles[next(numbered, step.roads[0])] += step.miles
        gaps = [haversine(a, b) for a, b in zip(step.points, step.points[1:])]
        total = sum(gaps)
        if not total:
            seconds[-1] += step.seconds
            continue
        for point, gap in zip(step.points[1:], gaps):
            points.append(point)
            miles.append(miles[-1] + step.miles * gap / total)
            seconds.append(seconds[-1] + step.seconds * gap / total)
    if len(points) < 2:
        raise PlanningError("Origin and destination are too close together.")
    return Route(TimedPath(points, miles, seconds).simplified(SIMPLIFY_MI), dict(road_miles))


def _road_label(name: str) -> str:
    """'I 80 East' -> 'I-80', so both directions of a highway count as one road."""
    words = name.split()
    if words and words[-1] in {"North", "South", "East", "West"}:
        words.pop()
    if len(words) > 1 and words[1][:1].isdigit() and len(words[0]) <= 3:
        return f"{words[0]}-{words[1]}"
    return " ".join(words)


def _name_routes(routes: list[Route]) -> list[Route]:
    """Name each route after its main road plus the road that sets it apart from the others."""
    named = []
    for route in routes:
        others = [other.road_miles for other in routes if other is not route]

        def extra_miles(road: str) -> float:
            return route.road_miles[road] - max((o.get(road, 0.0) for o in others), default=0.0)

        roads = sorted(route.road_miles, key=route.road_miles.get, reverse=True)
        distinctive = sorted(roads, key=extra_miles, reverse=True)
        picks = list(dict.fromkeys([*roads[:1], *distinctive[:1], *roads[1:2]]))[:2]
        picks.sort(key=route.road_miles.get, reverse=True)
        named.append(replace(route, name=" / ".join(picks) or "Local roads"))
    return named


class Valhalla:
    truck_aware = True

    def __init__(self, load_lb: float):
        self.weight_tonnes = round((load_lb + EMPTY_TRUCK_LB) / LB_PER_TONNE, 1)

    def fetch(self, origin: LatLon, destination: LatLon, via: LatLon | None = None) -> list[Route]:
        locations = [{"lat": origin[0], "lon": origin[1]}]
        if via:
            locations.append(
                {
                    "lat": via[0],
                    "lon": via[1],
                    "type": "through",
                    "radius": 200,
                    # Snap to a real highway, never a farm track.
                    "search_filter": {"min_road_class": "primary"},
                }
            )
        locations.append({"lat": destination[0], "lon": destination[1]})
        body = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {"truck": {"weight": self.weight_tonnes}},
            "alternates": 0 if via else ROUTE_COUNT - 1,
            "units": "miles",
            "directions_type": "maneuvers",
        }
        try:
            response = session.post(f"{settings.VALHALLA_URL}/route", json=body, timeout=TIMEOUT)
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise EngineUnavailable(f"Valhalla request failed: {exc}") from exc
        if not response.ok:
            if data.get("error_code") in VALHALLA_NO_ROUTE_CODES:
                raise PlanningError("No truck route was found between these places.")
            raise EngineUnavailable(f"Valhalla: {data.get('error', response.status_code)}")
        trips = [data["trip"], *(alt["trip"] for alt in data.get("alternates", []))]
        return [self._parse(trip) for trip in trips]

    @staticmethod
    def _parse(trip: dict) -> Route:
        steps = []
        for leg in trip["legs"]:
            shape = decode_polyline(leg["shape"])
            for maneuver in leg["maneuvers"]:
                start, end = maneuver["begin_shape_index"], maneuver["end_shape_index"]
                steps.append(
                    _Step(
                        points=shape[start : end + 1],
                        miles=maneuver["length"],
                        seconds=maneuver["time"],
                        roads=[_road_label(n) for n in maneuver.get("street_names", [])],
                    )
                )
        return _build_route(steps)


class Osrm:
    truck_aware = False

    def fetch(self, origin: LatLon, destination: LatLon, via: LatLon | None = None) -> list[Route]:
        stops = [origin, *([via] if via else []), destination]
        coordinates = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in stops)
        try:
            response = session.get(
                f"{settings.OSRM_URL}/route/v1/driving/{coordinates}",
                params={
                    "steps": "true",
                    "overview": "false",
                    "geometries": "polyline6",
                    "alternatives": "false" if via else str(ROUTE_COUNT),
                    "continue_straight": "true",
                },
                timeout=TIMEOUT,
            )
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise EngineUnavailable(f"OSRM request failed: {exc}") from exc
        if data.get("code") in {"NoRoute", "NoSegment"}:
            raise PlanningError("No driving route was found between these places.")
        if data.get("code") != "Ok":
            raise EngineUnavailable(f"OSRM: {data.get('message', response.status_code)}")
        return [self._parse(route) for route in data["routes"]]

    @staticmethod
    def _parse(route: dict) -> Route:
        steps = []
        for leg in route["legs"]:
            for step in leg["steps"]:
                refs = [r.strip() for r in step.get("ref", "").split(";") if r.strip()]
                steps.append(
                    _Step(
                        points=decode_polyline(step["geometry"]),
                        miles=step["distance"] / 1609.344,
                        seconds=step["duration"],
                        roads=[_road_label(r) for r in refs or [step.get("name", "")] if r],
                    )
                )
        return _build_route(steps)


def _pick_distinct(
    candidates: list[Route], chosen: list[Route], min_difference: float
) -> list[Route]:
    """Add the fastest candidates that differ enough from everything already chosen."""
    chosen = list(chosen)
    for route in sorted(candidates, key=lambda r: r.path.duration):
        if len(chosen) == ROUTE_COUNT:
            break
        if all(difference(route.path, other.path) >= min_difference for other in chosen):
            chosen.append(route)
    return chosen


def _collect(engine, origin: LatLon, destination: LatLon) -> list[Route]:
    direct = engine.fetch(origin, destination)
    chosen = _pick_distinct(direct, [], MIN_DIFFERENCE)
    fastest = chosen[0].path.duration

    def detour(ratio: float) -> Route | None:
        try:
            via = offset_midpoint(origin, destination, ratio)
            route = engine.fetch(origin, destination, via)[0]
        except (EngineUnavailable, PlanningError) as exc:
            logger.info("Detour %+.2f skipped: %s", ratio, exc)
            return None
        too_slow = route.path.duration > fastest * MAX_DETOUR
        return None if too_slow or backtrack_share(route.path) > MAX_BACKTRACK else route

    for ratios in DETOUR_ROUNDS:
        if len(chosen) == ROUTE_COUNT:
            break
        with ThreadPoolExecutor(max_workers=len(ratios)) as pool:
            detours = [route for route in pool.map(detour, ratios) if route]
        chosen = _pick_distinct(detours, chosen, MIN_DIFFERENCE)

    # A similar route beats a missing one, but only after real alternatives ran out.
    chosen = _pick_distinct(direct, chosen, LAST_RESORT_DIFFERENCE)
    return _name_routes(sorted(chosen, key=lambda r: r.path.duration))


def find_routes(origin: LatLon, destination: LatLon, load_lb: float) -> RouteSet:
    """Up to three distinct routes, fastest first."""
    valhalla = Valhalla(load_lb)
    key = f"routes:{origin}:{destination}:{valhalla.weight_tonnes}".replace(" ", "")
    if cached := cache.get(key):
        return cached

    engines = [valhalla, Osrm()]
    if haversine(origin, destination) > VALHALLA_MAX_MI:
        engines = [Osrm()]
    for engine in engines:
        try:
            result = RouteSet(_collect(engine, origin, destination), engine.truck_aware)
        except EngineUnavailable as exc:
            logger.warning("%s", exc)
            continue
        cache.set(key, result, CACHE_SECONDS)
        return result
    raise UpstreamError("The routing service is not responding. Please try again in a minute.")
