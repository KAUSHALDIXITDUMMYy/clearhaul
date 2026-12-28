import type { Route, RoutePath } from "../types";

type LngLat = [number, number];

/** Where the truck is after `seconds` of driving. */
export function positionAt({ coordinates, elapsed_s }: RoutePath, seconds: number): LngLat {
  const last = coordinates.length - 1;
  if (seconds <= 0) return coordinates[0];
  if (seconds >= elapsed_s[last]) return coordinates[last];
  let low = 0;
  let high = last;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (elapsed_s[middle] <= seconds) low = middle;
    else high = middle;
  }
  const span = elapsed_s[high] - elapsed_s[low];
  const t = span ? (seconds - elapsed_s[low]) / span : 0;
  const [a, b] = [coordinates[low], coordinates[high]];
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}

/** The point of a route that is farthest from the other routes: the clearest place for its label. */
export function labelPosition(route: Route, routes: Route[]): LngLat {
  const samples = (r: Route) =>
    Array.from({ length: 60 }, (_, i) => positionAt(r.path, (r.duration_s * (i + 0.5)) / 60));
  const others = routes.filter((other) => other !== route).flatMap(samples);
  let best = positionAt(route.path, route.duration_s / 2);
  let bestDistance = 0;
  for (const point of samples(route)) {
    const nearest = Math.min(
      ...others.map(([lon, lat]) => Math.hypot((lon - point[0]) * 0.77, lat - point[1])),
    );
    if (others.length && nearest > bestDistance) [best, bestDistance] = [point, nearest];
  }
  return best;
}
