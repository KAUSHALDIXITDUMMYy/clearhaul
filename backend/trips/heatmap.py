"""Hourly weather grid around the routes, for the 0-48 hour heatmap."""

import math

from .geo import MILES_PER_DEG_LAT, LatLon, haversine
from .risk import THRESHOLDS, displayed, intensity
from .weather import HOUR, get_forecasts

HOURS = 48
MAX_CELLS = 250  # keeps one trip well inside the weather quota
SPACINGS_DEG = (0.1, 0.15, 0.2, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)
MIN_RADIUS_MI, MAX_RADIUS_MI = 15, 45


def corridor_radius(paths: list[list[LatLon]]) -> float:
    span = max(haversine(path[0], path[-1]) for path in paths)
    return min(MAX_RADIUS_MI, max(MIN_RADIUS_MI, span * 0.12))


def _densify(path: list[LatLon], step_mi: float) -> list[LatLon]:
    points = [path[0]]
    for a, b in zip(path, path[1:]):
        count = max(1, math.ceil(haversine(a, b) / step_mi))
        points += [
            (a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count)
            for i in range(1, count + 1)
        ]
    return points


def _cells_near(points: list[LatLon], dlat: float, dlon: float, radius: float) -> set[tuple[int, int]]:
    """Grid cells needed to interpolate anywhere within `radius` of the points."""
    # One extra cell on every side, so the corridor's edge has neighbours to blend with.
    rows = radius / MILES_PER_DEG_LAT / dlat + 1
    cells = set()
    for lat, lon in points:
        mi_per_deg_lon = MILES_PER_DEG_LAT * math.cos(math.radians(lat))
        cols = radius / mi_per_deg_lon / dlon + 1
        row0, col0 = lat / dlat, lon / dlon
        for row in range(math.ceil(row0 - rows), math.floor(row0 + rows) + 1):
            half_width = cols * math.sqrt(max(0.0, 1 - ((row - row0) / rows) ** 2))
            for col in range(math.ceil(col0 - half_width), math.floor(col0 + half_width) + 1):
                cells.add((row, col))
    return cells


def choose_grid(paths: list[list[LatLon]], radius: float) -> tuple[float, float, list[tuple[int, int]]]:
    """The finest grid covering the corridor with at most MAX_CELLS cells."""
    latitudes = [lat for path in paths for lat, _ in path]
    stretch = 1 / math.cos(math.radians((min(latitudes) + max(latitudes)) / 2))
    points = list({(round(a, 2), round(b, 2)) for path in paths for a, b in _densify(path, 8)})
    for dlat in SPACINGS_DEG:
        dlon = round(dlat * stretch / 0.05) * 0.05  # roughly square cells
        cells = _cells_near(points, dlat, dlon, radius)
        if len(cells) <= MAX_CELLS:
            break
    return dlat, dlon, sorted(cells)


def build_heatmap(paths: list[list[LatLon]], departure: float, load_lb: float) -> dict:
    radius = corridor_radius(paths)
    dlat, dlon, cells = choose_grid(paths, radius)
    locations = [(round(row * dlat, 3), round(col * dlon, 3)) for row, col in cells]
    forecasts = get_forecasts(locations, until=departure + (HOURS + 1) * HOUR)

    layers = {name: [] for name in ("risk", "wind", "rain", "snow")}
    for hour in range(HOURS + 1):
        readings = [forecasts[location].at(departure + hour * HOUR) for location in locations]
        layers["risk"].append([r and round(intensity(r, load_lb), 2) for r in readings])
        layers["wind"].append([r and displayed(r.wind_mph, "wind") for r in readings])
        layers["rain"].append([r and displayed(r.rain_in_hr, "rain") for r in readings])
        layers["snow"].append([r and displayed(r.snow_in_hr, "snow") for r in readings])

    return {
        "hours": HOURS,
        "radius_mi": round(radius, 1),
        "dlat": dlat,
        "dlon": round(dlon, 2),
        "cells": cells,
        "thresholds": THRESHOLDS,
        "layers": layers,
    }
