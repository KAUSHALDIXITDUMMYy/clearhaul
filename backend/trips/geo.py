"""Geometry helpers. Coordinates are (lat, lon) in degrees and distances are miles."""

import math
from bisect import bisect_right
from dataclasses import dataclass

EARTH_RADIUS_MI = 3958.8
MILES_PER_DEG_LAT = 69.0

LatLon = tuple[float, float]


def haversine(a: LatLon, b: LatLon) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    factor = 10**precision
    points, lat, lon, i = [], 0, 0, 0
    while i < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[i]) - 63
                i += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


@dataclass(frozen=True)
class TimedPath:
    """A polyline with cumulative miles and driving seconds at every vertex."""

    points: list[LatLon]
    miles: list[float]
    seconds: list[float]

    @property
    def length(self) -> float:
        return self.miles[-1]

    @property
    def duration(self) -> float:
        return self.seconds[-1]

    def at(self, mile: float) -> tuple[LatLon, float]:
        """Position and elapsed seconds at a distance along the path."""
        mile = min(max(mile, 0.0), self.length)
        i = min(max(bisect_right(self.miles, mile) - 1, 0), len(self.points) - 2)
        span = self.miles[i + 1] - self.miles[i]
        t = (mile - self.miles[i]) / span if span else 0.0
        (lat1, lon1), (lat2, lon2) = self.points[i], self.points[i + 1]
        point = (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)
        return point, self.seconds[i] + (self.seconds[i + 1] - self.seconds[i]) * t

    def sample(self, step: float) -> list[LatLon]:
        count = max(2, math.ceil(self.length / step) + 1)
        return [self.at(self.length * i / (count - 1))[0] for i in range(count)]

    def simplified(self, tolerance_mi: float) -> "TimedPath":
        keep = _douglas_peucker(self.points, tolerance_mi)
        return TimedPath(
            [self.points[i] for i in keep],
            [self.miles[i] for i in keep],
            [self.seconds[i] for i in keep],
        )

    def with_vertices_at(self, stops: list[float]) -> "TimedPath":
        """The same path, with an exact vertex added at each given mile."""
        extra = [(m, *self.at(m)) for m in stops if 0 < m < self.length]
        rows = list(zip(self.miles, self.points, self.seconds))
        merged = {row[0]: row for row in [*extra, *rows]}
        ordered = [merged[m] for m in sorted(merged)]
        return TimedPath([r[1] for r in ordered], [r[0] for r in ordered], [r[2] for r in ordered])


_CHUNK = 256


def _douglas_peucker(points: list[LatLon], tolerance_mi: float) -> list[int]:
    """Indices of the vertices to keep (iterative, so long routes cannot overflow the stack)."""
    if len(points) < 3:
        return list(range(len(points)))
    lon_scale = MILES_PER_DEG_LAT * math.cos(math.radians(points[len(points) // 2][0]))
    xy = [(lon * lon_scale, lat * MILES_PER_DEG_LAT) for lat, lon in points]
    # Working in fixed-size chunks keeps the cost linear on coast-to-coast routes.
    ends = [*range(0, len(points) - 1, _CHUNK), len(points) - 1]
    keep = set(ends)
    stack = list(zip(ends, ends[1:]))
    limit = tolerance_mi**2
    while stack:
        start, end = stack.pop()
        ax, ay = xy[start]
        dx, dy = xy[end][0] - ax, xy[end][1] - ay
        norm = dx * dx + dy * dy
        worst, index = limit, -1
        for i in range(start + 1, end):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = (px * dx + py * dy) / norm if norm else 0.0
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            distance = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if distance > worst:
                worst, index = distance, i
        if index >= 0:
            keep.add(index)
            stack += [(start, index), (index, end)]
    return sorted(keep)


# --- Comparing routes ---

_CELL_DEG = 0.02  # about 1.4 miles


def _cell(point: LatLon) -> tuple[int, int]:
    return round(point[0] / _CELL_DEG), round(point[1] / _CELL_DEG)


def difference(a: TimedPath, b: TimedPath) -> float:
    """Share (0-1) of path `a` that runs on different roads from path `b`."""
    covered = {
        (row + dr, col + dc)
        for row, col in map(_cell, b.sample(0.7))
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
    }
    samples = a.sample(max(0.5, a.length / 400))
    return sum(_cell(p) not in covered for p in samples) / len(samples)


def backtrack_share(path: TimedPath) -> float:
    """Share of the path that drives over road it has already used (out-and-back spurs)."""
    first_visit: dict[tuple[int, int], int] = {}
    samples = path.sample(0.5)
    repeats = 0
    for i, (lat, lon) in enumerate(samples):
        seen = first_visit.setdefault((round(lat / 0.005), round(lon / 0.005)), i)
        repeats += i - seen > 6  # more than three miles further along
    return repeats / len(samples)


def offset_midpoint(a: LatLon, b: LatLon, ratio: float) -> LatLon:
    """The a-b midpoint pushed sideways by `ratio` times the a-b distance."""
    scale = math.cos(math.radians((a[0] + b[0]) / 2))
    dx, dy = (b[1] - a[1]) * scale, b[0] - a[0]
    return (a[0] + b[0]) / 2 + dx * ratio, (a[1] + b[1]) / 2 - dy * ratio / scale
