import {
  AttributionControl,
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef, useState } from "react";
import type { HourStore } from "../lib/hourStore";
import { HeatmapOverlay } from "../map/heatLayer";
import { labelPosition, positionAt } from "../map/path";
import { checkpointCard } from "../map/popup";
import {
  addRouteLayers,
  CHECKPOINT_LAYER,
  highlightRoute,
  ROUTE_HIT_LAYER,
  setRouteData,
} from "../map/routeLayers";
import type { HeatLayer, Heatmap, Plan } from "../types";

setWorkerUrl(workerUrl);

const BASEMAP = "https://tiles.openfreemap.org/styles/positron";
const PHONE = "(max-width: 820px)";
const CONTINENTAL_US: [number, number, number, number] = [-124.5, 25, -67, 49.5];

interface Props {
  plan: Plan | null;
  heatmap: Heatmap | null;
  layer: HeatLayer;
  selectedId: string;
  activeCheckpoint: number | null;
  hourStore: HourStore;
  onSelectRoute: (id: string) => void;
  onActivateCheckpoint: (index: number | null) => void;
}

function markerElement(className: string, text = ""): HTMLElement {
  const element = document.createElement("div");
  element.className = className;
  element.textContent = text;
  return element;
}

const TRUCK_ICON =
  '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M1 5h13v11H9.8a2.8 2.8 0 0 0-5.6 0H1zm14 3h4l4 4.5V16h-1.2a2.8 2.8 0 0 0-5.6 0H15zM7 14.5a2 2 0 1 1 0 4 2 2 0 0 1 0-4zm12 0a2 2 0 1 1 0 4 2 2 0 0 1 0-4z"/></svg>';

export default function MapView(props: Props) {
  const { plan, heatmap, layer, selectedId, activeCheckpoint, hourStore } = props;
  const { onSelectRoute, onActivateCheckpoint } = props;
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [failed, setFailed] = useState(false);
  const selected = plan?.routes.find((route) => route.id === selectedId);

  useEffect(() => {
    const phone = window.matchMedia(PHONE).matches;
    const instance = new MapLibreMap({
      container: container.current!,
      style: BASEMAP,
      bounds: CONTINENTAL_US,
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
      cooperativeGestures: phone, // one finger scrolls the page, two move the map
    });
    instance.touchZoomRotate.disableRotation();
    instance.addControl(new NavigationControl({ showCompass: false }), "top-right");
    instance.addControl(
      new AttributionControl({
        compact: true,
        customAttribution:
          'Weather: <a href="https://open-meteo.com/">Open-Meteo</a> | Routing: <a href="https://valhalla.github.io/valhalla/">Valhalla</a>, <a href="https://project-osrm.org/">OSRM</a>',
      }),
      "top-left",
    );
    instance.once("load", () => {
      if (phone) {
        const credits = container.current?.querySelector(".maplibregl-ctrl-attrib");
        credits?.classList.remove("maplibregl-compact-show");
        credits?.removeAttribute("open");
      }
      addRouteLayers(instance);
      setMap(instance);
    });
    // Errors after the style has arrived are single missing tiles, which are harmless.
    let hasStyle = false;
    instance.once("styledata", () => (hasStyle = true));
    instance.on("error", () => {
      if (!hasStyle) setFailed(true);
    });
    return () => {
      setMap(null);
      instance.remove();
    };
  }, []);

  // Routes, their labels and the camera.
  useEffect(() => {
    if (!map || !plan) return;
    setRouteData(map, plan);
    const bounds = new LngLatBounds();
    for (const { path } of plan.routes) path.coordinates.forEach((point) => bounds.extend(point));
    const { clientWidth, clientHeight } = map.getContainer();
    const roomy = clientHeight > 500 && clientWidth > 500;
    map.fitBounds(bounds, {
      padding: roomy
        ? { top: 50, left: 50, right: 50, bottom: 210 }
        : { top: 40, left: 25, right: 25, bottom: 40 },
      duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 900,
    });
    const { coordinates } = plan.routes[0].path;
    const ends = [
      new Marker({ element: markerElement("map-stop", "Start"), anchor: "bottom", offset: [0, -10] }).setLngLat(coordinates[0]),
      new Marker({ element: markerElement("map-stop", "End"), anchor: "bottom", offset: [0, -10] }).setLngLat(coordinates.at(-1)!),
    ];
    ends.forEach((marker) => marker.addTo(map));
    return () => ends.forEach((marker) => marker.remove());
  }, [map, plan]);

  useEffect(() => {
    if (!map || !plan || !selectedId) return;
    highlightRoute(map, selectedId);
    const labels = plan.routes.map((route) => {
      const state = route.id === selectedId ? " selected" : "";
      const element = markerElement(`map-label route-letter${state}`, route.id);
      element.addEventListener("click", () => onSelectRoute(route.id));
      return new Marker({ element }).setLngLat(labelPosition(route, plan.routes)).addTo(map);
    });
    return () => labels.forEach((label) => label.remove());
  }, [map, plan, selectedId, onSelectRoute]);

  // Clicking a route or one of its checkpoints.
  useEffect(() => {
    if (!map) return;
    const layers = [CHECKPOINT_LAYER, ROUTE_HIT_LAYER];
    const pick = (point: { x: number; y: number }) =>
      map.queryRenderedFeatures([point.x, point.y], { layers });
    const onClick = (event: { point: { x: number; y: number } }) => {
      const features = pick(event.point);
      const checkpoint = features.find((feature) => feature.layer.id === CHECKPOINT_LAYER);
      if (checkpoint) onActivateCheckpoint(checkpoint.properties.index);
      else if (features.length) onSelectRoute(features[0].properties.route);
      else onActivateCheckpoint(null);
    };
    const onMove = (event: { point: { x: number; y: number } }) => {
      map.getCanvas().style.cursor = pick(event.point).length ? "pointer" : "";
    };
    map.on("click", onClick);
    map.on("mousemove", onMove);
    return () => {
      map.off("click", onClick);
      map.off("mousemove", onMove);
    };
  }, [map, onSelectRoute, onActivateCheckpoint]);

  useEffect(() => {
    if (!map || !selected || activeCheckpoint === null) return;
    const checkpoint = selected.checkpoints[activeCheckpoint];
    const popup = new Popup({ offset: 12, closeButton: false, closeOnClick: false, maxWidth: "260px" })
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(checkpointCard(checkpoint))
      .addTo(map);
    if (!map.getBounds().contains([checkpoint.lon, checkpoint.lat])) {
      map.easeTo({ center: [checkpoint.lon, checkpoint.lat] });
    }
    return () => {
      popup.remove();
    };
  }, [map, selected, activeCheckpoint]);

  // The truck follows the time slider.
  useEffect(() => {
    if (!map || !selected) return;
    const element = markerElement("map-truck");
    element.innerHTML = TRUCK_ICON;
    const position = () => positionAt(selected.path, hourStore.get() * 3600);
    const truck = new Marker({ element }).setLngLat(position()).addTo(map);
    const unsubscribe = hourStore.subscribe(() => truck.setLngLat(position()));
    return () => {
      unsubscribe();
      truck.remove();
    };
  }, [map, selected, hourStore]);

  const overlay = useRef<HeatmapOverlay | null>(null);
  useEffect(() => {
    if (!map || !plan || !heatmap) return;
    const paths = plan.routes.map((route) =>
      route.checkpoints.map(({ lon, lat }): [number, number] => [lon, lat]),
    );
    const labelsStart = map.getStyle().layers.find((item) => item.type === "symbol")!.id;
    const current = new HeatmapOverlay(map, heatmap, paths, labelsStart);
    overlay.current = current;
    return () => {
      overlay.current = null;
      current.remove();
    };
  }, [map, plan, heatmap]);

  useEffect(() => {
    const show = () => overlay.current?.show(layer, hourStore.get());
    show();
    return hourStore.subscribe(show);
  }, [map, plan, heatmap, layer, hourStore]);

  return (
    <>
      <div ref={container} className="map" role="region" aria-label="Route map" />
      {failed && <p className="map-error">The base map didn’t load. Refresh the page to try again.</p>}
    </>
  );
}
