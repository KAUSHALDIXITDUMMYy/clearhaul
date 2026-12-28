import { describe, expect, it } from "vitest";
import { RAMP, RAMP_SIZE, toScale } from "../lib/risk";
import type { Heatmap } from "../types";
import { HeatField } from "./heatField";
import { positionAt } from "./path";

const cells: [number, number][] = [];
for (let row = 38; row <= 42; row++) for (let col = -104; col <= -96; col++) cells.push([row, col]);

const uniform = (value: number | null) => cells.map(() => value);

const heatmap = (hours: (number | null)[][]): Heatmap => ({
  hours: hours.length - 1,
  radius_mi: 40,
  dlat: 1,
  dlon: 1,
  cells,
  thresholds: { wind: [25, 35, 45, 55], rain: [0.1, 0.25, 0.5, 1], snow: [0.5, 1, 2, 3] },
  layers: { risk: hours, wind: hours, rain: hours, snow: hours },
});

const path: [number, number][] = [[-102, 40], [-98, 40]];

function centrePixel(field: HeatField, layer: "risk" | "wind", hour: number) {
  const buffer = new Uint8ClampedArray(field.width * field.height * 4);
  field.paint(layer, hour, buffer);
  const i = (Math.floor(field.height / 2) * field.width + Math.floor(field.width / 2)) * 4;
  return { centre: [...buffer.slice(i, i + 4)], corner: [...buffer.slice(0, 4)] };
}

const colour = (scale: number) => {
  const i = Math.round((scale / 4) * (RAMP_SIZE - 1)) * 4;
  return [...RAMP.slice(i, i + 4)];
};

describe("HeatField", () => {
  it("colours the corridor and leaves the rest transparent", () => {
    const { centre, corner } = centrePixel(new HeatField(heatmap([uniform(3)]), [path]), "risk", 0);
    expect(centre).toEqual(colour(3));
    expect(corner[3]).toBe(0);
  });

  it("blends between forecast hours", () => {
    const field = new HeatField(heatmap([uniform(1), uniform(3)]), [path]);
    expect(centrePixel(field, "risk", 0.5).centre).toEqual(colour(2));
    expect(centrePixel(field, "risk", 99).centre).toEqual(colour(3));
  });

  it("puts raw readings on the risk scale", () => {
    const field = new HeatField(heatmap([uniform(45)]), [path]);
    expect(centrePixel(field, "wind", 0).centre).toEqual(colour(3));
  });

  it("shows nothing where there is no forecast", () => {
    const field = new HeatField(heatmap([uniform(null)]), [path]);
    expect(centrePixel(field, "risk", 0).centre[3]).toBe(0);
  });
});

describe("toScale", () => {
  it("maps thresholds to whole levels", () => {
    const wind = [25, 35, 45, 55];
    expect([0, 12.5, 25, 40, 55, 80].map((v) => toScale(v, wind))).toEqual([0, 0.5, 1, 2.5, 4, 4]);
  });
});

describe("positionAt", () => {
  it("interpolates by driving time and stops at both ends", () => {
    const route = { coordinates: [[0, 0], [1, 0], [1, 2]] as [number, number][], elapsed_s: [0, 100, 300], segments: [] };
    expect(positionAt(route, -5)).toEqual([0, 0]);
    expect(positionAt(route, 200)).toEqual([1, 1]);
    expect(positionAt(route, 999)).toEqual([1, 2]);
  });
});
