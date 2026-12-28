/** Low, Moderate, High, Severe, No travel. */
export type Level = 0 | 1 | 2 | 3 | 4;

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export type Interval = 10 | 25 | 50;

export interface TripRequest {
  origin: Place;
  destination: Place;
  departure: string;
  loadLb: number;
  intervalMi: Interval;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  timezone: string;
  level: Level;
  reason: string;
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  wind_level: Level;
  rain_level: Level;
  snow_level: Level;
}

/** A stretch of one risk level, as an index range into the path coordinates. */
export interface Segment {
  level: Level;
  start: number;
  end: number;
}

export interface RoutePath {
  coordinates: [number, number][];
  elapsed_s: number[];
  segments: Segment[];
}

export interface Route {
  id: string;
  name: string;
  rank: number;
  travelable: boolean;
  distance_mi: number;
  duration_s: number;
  arrival: string;
  average_risk: number;
  worst_level: Level;
  worst_reason: string;
  worst_mile: number;
  miles_by_level: [number, number, number, number, number];
  path: RoutePath;
  checkpoints: Checkpoint[];
}

export interface Plan {
  departure: string;
  load_lb: number;
  interval_mi: Interval;
  travelable: boolean;
  recommended_id: string;
  reason: string;
  notices: string[];
  routes: Route[];
}

export type HeatLayer = "risk" | "wind" | "rain" | "snow";

export interface Heatmap {
  hours: number;
  radius_mi: number;
  dlat: number;
  dlon: number;
  /** [row, column] of each cell: latitude = row * dlat, longitude = column * dlon. */
  cells: [number, number][];
  thresholds: Record<Exclude<HeatLayer, "risk">, [number, number, number, number]>;
  /** layers[name][hour][cell]; null where there is no forecast. */
  layers: Record<HeatLayer, (number | null)[][]>;
}
