import type { CanvasSource, Map as MapLibreMap } from "maplibre-gl";
import type { HeatLayer, Heatmap } from "../types";
import { HeatField } from "./heatField";

const ID = "heatmap";

/** Shows a HeatField on the map, redrawing at most once per animation frame. */
export class HeatmapOverlay {
  private readonly field: HeatField;
  private readonly canvas = document.createElement("canvas");
  private readonly context: CanvasRenderingContext2D;
  private readonly image: ImageData;
  private frame = 0;
  private layer: HeatLayer = "risk";
  private hour = 0;

  constructor(
    private readonly map: MapLibreMap,
    heatmap: Heatmap,
    paths: [number, number][][],
    beforeLayer: string,
  ) {
    this.field = new HeatField(heatmap, paths);
    this.canvas.width = this.field.width;
    this.canvas.height = this.field.height;
    this.context = this.canvas.getContext("2d")!;
    this.image = this.context.createImageData(this.field.width, this.field.height);
    map.addSource(ID, {
      type: "canvas",
      canvas: this.canvas,
      coordinates: this.field.corners,
      animate: false,
    });
    map.addLayer(
      {
        id: ID,
        type: "raster",
        source: ID,
        paint: { "raster-fade-duration": 0, "raster-resampling": "linear" },
      },
      beforeLayer,
    );
  }

  show(layer: HeatLayer, hour: number): void {
    this.layer = layer;
    this.hour = hour;
    this.frame ||= requestAnimationFrame(this.draw);
  }

  remove(): void {
    cancelAnimationFrame(this.frame);
    this.map.removeLayer(ID);
    this.map.removeSource(ID);
  }

  private readonly draw = () => {
    this.frame = 0;
    this.field.paint(this.layer, this.hour, this.image.data);
    this.context.putImageData(this.image, 0, 0);
    // Playing for one tick uploads the canvas once, instead of on every map frame.
    const source = this.map.getSource<CanvasSource>(ID);
    source?.play();
    source?.pause();
    this.map.triggerRepaint();
  };
}
