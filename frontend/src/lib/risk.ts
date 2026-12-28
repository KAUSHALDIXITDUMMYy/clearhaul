import type { HeatLayer, Heatmap, Level } from "../types";

export const LEVELS: { name: string; color: string; ink: string }[] = [
  { name: "Low", color: "#2f9e6e", ink: "#ffffff" },
  { name: "Moderate", color: "#f2c230", ink: "#22282b" },
  { name: "High", color: "#ee7b22", ink: "#22282b" },
  { name: "Severe", color: "#c8282d", ink: "#ffffff" },
  { name: "No travel", color: "#551a6b", ink: "#ffffff" },
];

export const levelName = (level: Level) => LEVELS[level].name;

export const HEAT_LAYERS: { id: HeatLayer; label: string; unit: string }[] = [
  { id: "risk", label: "Risk", unit: "" },
  { id: "wind", label: "Wind", unit: "mph" },
  { id: "rain", label: "Rain", unit: "in/hr" },
  { id: "snow", label: "Snow", unit: "in/hr" },
];

/** Places a raw reading on the 0-4 risk scale, linear inside each band. */
export function toScale(value: number, thresholds: readonly number[]): number {
  let lower = 0;
  for (let band = 0; band < thresholds.length; band++) {
    if (value < thresholds[band]) return band + (value - lower) / (thresholds[band] - lower);
    lower = thresholds[band];
  }
  return thresholds.length;
}

export const layerScale = (heatmap: Heatmap, layer: HeatLayer) =>
  layer === "risk"
    ? (value: number) => value
    : (value: number) => toScale(value, heatmap.thresholds[layer]);

/** [scale position, r, g, b, alpha]: calm weather stays faint so trouble stands out. */
const STOPS: [number, number, number, number, number][] = [
  [0, 47, 158, 110, 0.14],
  [0.6, 47, 158, 110, 0.34],
  [1, 242, 194, 48, 0.56],
  [2, 238, 123, 34, 0.7],
  [3, 200, 40, 45, 0.78],
  [4, 85, 26, 107, 0.84],
];

export const RAMP_SIZE = 256;

/** RGBA lookup table for scale positions 0-4. */
export const RAMP: Uint8ClampedArray = (() => {
  const ramp = new Uint8ClampedArray(RAMP_SIZE * 4);
  for (let i = 0; i < RAMP_SIZE; i++) {
    const position = (i / (RAMP_SIZE - 1)) * 4;
    const next = Math.max(1, STOPS.findIndex((stop) => stop[0] >= position));
    const [a, b] = [STOPS[next - 1], STOPS[next]];
    const t = (position - a[0]) / (b[0] - a[0]);
    for (let channel = 0; channel < 4; channel++) {
      const value = a[channel + 1] + (b[channel + 1] - a[channel + 1]) * t;
      ramp[i * 4 + channel] = channel === 3 ? value * 255 : value;
    }
  }
  return ramp;
})();

export const RAMP_CSS = `linear-gradient(to right, ${STOPS.map(
  ([position, r, g, b, alpha]) => `rgb(${r} ${g} ${b} / ${alpha}) ${position * 25}%`,
).join(", ")})`;
