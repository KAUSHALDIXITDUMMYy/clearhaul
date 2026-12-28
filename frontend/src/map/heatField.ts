import { layerScale, RAMP, RAMP_SIZE } from "../lib/risk";
import type { HeatLayer, Heatmap } from "../types";

const MILES_PER_DEG = 69;
const MAX_SIDE_PX = 480;
const FADE_FROM = 0.55; // the edge fades out over the outer 45% of the corridor
const RADIANS = Math.PI / 180;

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * RADIANS) / 2)) / RADIANS;
const inverseMercator = (y: number) => (2 * Math.atan(Math.exp(y * RADIANS)) - Math.PI / 2) / RADIANS;

type LngLat = [number, number];

/**
 * Paints the hourly weather grid as a smooth image of the trip corridor.
 *
 * Everything that depends only on geometry (which pixels are in the corridor, which
 * four grid cells each one blends) is worked out once. A frame is then one pass over
 * the corridor's pixels, about a millisecond, so the slider can redraw at 60 fps.
 */
export class HeatField {
  readonly width: number;
  readonly height: number;
  /** Image corners for MapLibre: top left, top right, bottom right, bottom left. */
  readonly corners: [LngLat, LngLat, LngLat, LngLat];

  private readonly pixels: Uint32Array;
  private readonly opacity: Float32Array;
  private readonly corner: Uint16Array; // four cell indices per pixel
  private readonly weight: Float32Array; // and their blend weights
  private readonly scales = new Map<HeatLayer, Float32Array[]>();

  constructor(
    private readonly heatmap: Heatmap,
    paths: LngLat[][],
  ) {
    const radius = heatmap.radius_mi;
    const points = paths.flatMap((path) => densify(path, radius / 8));
    const lats = points.map((p) => p[1]);
    const lons = points.map((p) => p[0]);
    const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)];
    const padLat = radius / MILES_PER_DEG;
    const padLon = padLat / Math.cos(Math.max(Math.abs(minLat), Math.abs(maxLat)) * RADIANS);
    const west = Math.min(...lons) - padLon;
    const east = Math.max(...lons) + padLon;
    const [south, north] = [minLat - padLat, maxLat + padLat];
    // Rows are spaced evenly in Mercator, matching how the map stretches the image.
    const [bottom, top] = [mercator(south), mercator(north)];

    const degreesPerPixel = Math.max(east - west, top - bottom) / MAX_SIDE_PX;
    this.width = Math.max(1, Math.ceil((east - west) / degreesPerPixel));
    this.height = Math.max(1, Math.ceil((top - bottom) / degreesPerPixel));
    this.corners = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ];

    const rowLat = Array.from({ length: this.height }, (_, y) =>
      inverseMercator(top - ((y + 0.5) / this.height) * (top - bottom)),
    );
    const columnLon = (x: number) => west + ((x + 0.5) / this.width) * (east - west);

    // Distance from each pixel to the nearest route, found by stamping a disc at each point.
    const distance = new Float32Array(this.width * this.height).fill(Infinity);
    for (const [lon, lat] of points) {
      const lonMiles = MILES_PER_DEG * Math.cos(lat * RADIANS);
      const cx = ((lon - west) / (east - west)) * this.width - 0.5;
      const cy = ((top - mercator(lat)) / (top - bottom)) * this.height - 0.5;
      const reach = Math.ceil(radius / lonMiles / degreesPerPixel) + 1;
      const [x0, x1] = [Math.max(0, Math.floor(cx) - reach), Math.min(this.width - 1, Math.ceil(cx) + reach)];
      const [y0, y1] = [Math.max(0, Math.floor(cy) - reach), Math.min(this.height - 1, Math.ceil(cy) + reach)];
      for (let y = y0; y <= y1; y++) {
        const dy = (rowLat[y] - lat) * MILES_PER_DEG;
        for (let x = x0; x <= x1; x++) {
          const dx = (columnLon(x) - lon) * lonMiles;
          const d = Math.sqrt(dx * dx + dy * dy);
          const i = y * this.width + x;
          if (d < distance[i]) distance[i] = d;
        }
      }
    }

    const cellIndex = new Map(heatmap.cells.map(([row, col], i) => [`${row},${col}`, i]));
    const pixels: number[] = [];
    const opacity: number[] = [];
    const corner: number[] = [];
    const weight: number[] = [];
    for (let y = 0; y < this.height; y++) {
      const row = rowLat[y] / heatmap.dlat;
      const row0 = Math.floor(row);
      const ty = row - row0;
      for (let x = 0; x < this.width; x++) {
        const i = y * this.width + x;
        const edge = distance[i] / radius;
        if (edge >= 1) continue;
        const column = columnLon(x) / heatmap.dlon;
        const column0 = Math.floor(column);
        const tx = column - column0;
        const blend: [number | undefined, number][] = [
          [cellIndex.get(`${row0},${column0}`), (1 - tx) * (1 - ty)],
          [cellIndex.get(`${row0},${column0 + 1}`), tx * (1 - ty)],
          [cellIndex.get(`${row0 + 1},${column0}`), (1 - tx) * ty],
          [cellIndex.get(`${row0 + 1},${column0 + 1}`), tx * ty],
        ];
        const total = blend.reduce((sum, [cell, w]) => (cell === undefined ? sum : sum + w), 0);
        if (total <= 0) continue;
        pixels.push(i);
        const t = Math.max(0, (edge - FADE_FROM) / (1 - FADE_FROM));
        opacity.push(1 - t * t * (3 - 2 * t));
        for (const [cell, w] of blend) {
          corner.push(cell ?? 0);
          weight.push(cell === undefined ? 0 : w / total);
        }
      }
    }
    this.pixels = Uint32Array.from(pixels);
    this.opacity = Float32Array.from(opacity);
    this.corner = Uint16Array.from(corner);
    this.weight = Float32Array.from(weight);
  }

  /** Draws a layer at a (fractional) hour into an RGBA buffer of width x height pixels. */
  paint(layer: HeatLayer, hour: number, output: Uint8ClampedArray): void {
    const hours = this.scaled(layer);
    const h0 = Math.max(0, Math.min(Math.floor(hour), hours.length - 1));
    const h1 = Math.min(h0 + 1, hours.length - 1);
    const t = Math.max(0, Math.min(1, hour - h0));
    const cells = hours[h0].map((value, i) => value + (hours[h1][i] - value) * t);

    const { pixels, opacity, corner, weight } = this;
    for (let p = 0, k = 0; p < pixels.length; p++, k += 4) {
      const value =
        cells[corner[k]] * weight[k] +
        cells[corner[k + 1]] * weight[k + 1] +
        cells[corner[k + 2]] * weight[k + 2] +
        cells[corner[k + 3]] * weight[k + 3];
      const out = pixels[p] * 4;
      if (value !== value) {
        output[out + 3] = 0; // NaN: no forecast here, so show nothing
        continue;
      }
      const color = Math.round((value / 4) * (RAMP_SIZE - 1)) * 4;
      output[out] = RAMP[color];
      output[out + 1] = RAMP[color + 1];
      output[out + 2] = RAMP[color + 2];
      output[out + 3] = RAMP[color + 3] * opacity[p];
    }
  }

  /** Layer values on the 0-4 risk scale, converted once per layer. */
  private scaled(layer: HeatLayer): Float32Array[] {
    let hours = this.scales.get(layer);
    if (!hours) {
      const scale = layerScale(this.heatmap, layer);
      hours = this.heatmap.layers[layer].map((values) =>
        Float32Array.from(values, (value) => (value === null ? NaN : scale(value))),
      );
      this.scales.set(layer, hours);
    }
    return hours;
  }
}

function densify(path: LngLat[], stepMiles: number): LngLat[] {
  const points: LngLat[] = [path[0]];
  for (let i = 1; i < path.length; i++) {
    const [a, b] = [path[i - 1], path[i]];
    const gap =
      Math.hypot((b[0] - a[0]) * Math.cos(a[1] * RADIANS), b[1] - a[1]) * MILES_PER_DEG;
    const count = Math.max(1, Math.ceil(gap / stepMiles));
    for (let j = 1; j <= count; j++) {
      points.push([a[0] + ((b[0] - a[0]) * j) / count, a[1] + ((b[1] - a[1]) * j) / count]);
    }
  }
  return points;
}
