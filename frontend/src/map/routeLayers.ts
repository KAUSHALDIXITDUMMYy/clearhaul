import type { Feature, FeatureCollection } from "geojson";
import type {
  ExpressionSpecification,
  FilterSpecification,
  GeoJSONSource,
  Map as MapLibreMap,
} from "maplibre-gl";
import { LEVELS } from "../lib/risk";
import type { Plan } from "../types";

export const ROUTE_HIT_LAYER = "route-hit";
export const CHECKPOINT_LAYER = "checkpoints";

const INK = "#22282b";
const levelColor: ExpressionSpecification = [
  "match",
  ["get", "level"],
  ...LEVELS.flatMap(({ color }, level) => [level, color]),
  INK,
] as unknown as ExpressionSpecification;

const collection = (features: Feature[] = []): FeatureCollection => ({
  type: "FeatureCollection",
  features,
});

const isRoute = (id: string): FilterSpecification => ["==", ["get", "route"], id];
const isNotRoute = (id: string): FilterSpecification => ["!=", ["get", "route"], id];

export function addRouteLayers(map: MapLibreMap): void {
  map.addSource("routes", { type: "geojson", data: collection(), tolerance: 0.2 });
  map.addSource("checkpoints", { type: "geojson", data: collection() });
  const round = { "line-cap": "round", "line-join": "round" } as const;

  map.addLayer({
    id: "route-other-casing",
    type: "line",
    source: "routes",
    layout: round,
    paint: { "line-color": "#ffffff", "line-width": 6 },
  });
  map.addLayer({
    id: "route-other",
    type: "line",
    source: "routes",
    layout: round,
    paint: { "line-color": levelColor, "line-width": 3 },
  });
  map.addLayer({
    id: "route-selected-casing",
    type: "line",
    source: "routes",
    layout: round,
    paint: { "line-color": INK, "line-width": 9 },
  });
  map.addLayer({
    id: "route-selected",
    type: "line",
    source: "routes",
    layout: { "line-join": "round" },
    paint: { "line-color": levelColor, "line-width": 5 },
  });
  map.addLayer({
    id: ROUTE_HIT_LAYER,
    type: "line",
    source: "routes",
    paint: { "line-color": INK, "line-width": 22, "line-opacity": 0 },
  });
  map.addLayer({
    id: "checkpoints-other",
    type: "circle",
    source: "checkpoints",
    paint: {
      "circle-radius": 3,
      "circle-color": levelColor,
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1,
    },
  });
  map.addLayer({
    id: CHECKPOINT_LAYER,
    type: "circle",
    source: "checkpoints",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 4, 8, 7],
      "circle-color": levelColor,
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 2,
    },
  });
}

export function setRouteData(map: MapLibreMap, plan: Plan): void {
  map.getSource<GeoJSONSource>("routes")?.setData(
    collection(
      plan.routes.flatMap(({ id, path }) =>
        path.segments.map(({ level, start, end }) => ({
          type: "Feature" as const,
          properties: { route: id, level },
          geometry: { type: "LineString" as const, coordinates: path.coordinates.slice(start, end + 1) },
        })),
      ),
    ),
  );
  map.getSource<GeoJSONSource>("checkpoints")?.setData(
    collection(
      plan.routes.flatMap(({ id, checkpoints }) =>
        checkpoints.map(({ lon, lat, level }, index) => ({
          type: "Feature" as const,
          properties: { route: id, level, index },
          geometry: { type: "Point" as const, coordinates: [lon, lat] },
        })),
      ),
    ),
  );
}

export function highlightRoute(map: MapLibreMap, id: string): void {
  map.setFilter("route-other-casing", isNotRoute(id));
  map.setFilter("route-other", isNotRoute(id));
  map.setFilter("checkpoints-other", isNotRoute(id));
  map.setFilter("route-selected-casing", isRoute(id));
  map.setFilter("route-selected", isRoute(id));
  map.setFilter(CHECKPOINT_LAYER, isRoute(id));
}
