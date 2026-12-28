import { useEffect, useState } from "react";
import { clock } from "../lib/format";
import { type HourStore, useHour } from "../lib/hourStore";
import { HEAT_LAYERS, LEVELS, RAMP_CSS } from "../lib/risk";
import type { HeatLayer, Heatmap, Plan, Route } from "../types";

interface Props {
  plan: Plan;
  route: Route;
  heatmap: Heatmap | null;
  heatmapError: string;
  layer: HeatLayer;
  hourStore: HourStore;
  onLayerChange: (layer: HeatLayer) => void;
  onRetry: () => void;
}

const HOURS = 48;
const HOURS_PER_SECOND = 4;
const TICKS = [0, 12, 24, 36, 48];

/** Advances the shared hour on every frame while playing. */
function usePlayback(store: HourStore, playing: boolean, stop: () => void) {
  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const next = store.get() + ((now - previous) / 1000) * HOURS_PER_SECOND;
      previous = now;
      store.set(Math.min(next, HOURS));
      if (next >= HOURS) stop();
      else frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [store, playing, stop]);
}

export default function Timeline(props: Props) {
  const { plan, route, heatmap, heatmapError, layer, hourStore, onLayerChange, onRetry } = props;
  const [playing, setPlaying] = useState(false);
  const [stop] = useState(() => () => setPlaying(false));
  const hour = useHour(hourStore);
  usePlayback(hourStore, playing, stop);

  const time = clock(Date.parse(plan.departure) + hour * 3_600_000, route.checkpoints[0].timezone);
  const { unit } = HEAT_LAYERS.find((item) => item.id === layer)!;
  const thresholds = layer === "risk" ? null : heatmap?.thresholds[layer];

  return (
    <section className="timeline" aria-label="Weather heatmap">
      <div className="timeline-top">
        <div className="segmented">
          {HEAT_LAYERS.map(({ id, label }) => (
            <label key={id}>
              <input type="radio" name="layer" checked={layer === id} onChange={() => onLayerChange(id)} />
              <span>{label}</span>
            </label>
          ))}
        </div>
        <output className="timeline-time" htmlFor="hour">
          <strong>+{Math.floor(hour)} h</strong> {time}
        </output>
      </div>
      <div className="timeline-slider">
        <button
          type="button"
          className="play"
          aria-label={playing ? "Pause" : "Play forecast"}
          onClick={() => {
            if (!playing && hour >= HOURS) hourStore.set(0);
            setPlaying(!playing);
          }}
        >
          <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true">
            {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M4 1.5v13l10-6.5z" />}
          </svg>
        </button>
        <div className="slider">
          <input
            id="hour"
            type="range"
            min={0}
            max={HOURS}
            step={0.1}
            value={hour}
            aria-label="Hours after departure"
            aria-valuetext={`${Math.floor(hour)} hours after departure, ${time}`}
            style={{ "--fill": `${(hour / HOURS) * 100}%` } as React.CSSProperties}
            onChange={(event) => {
              setPlaying(false);
              hourStore.set(Number(event.target.value));
            }}
            onKeyDown={(event) => {
              const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
              if (!step) return;
              event.preventDefault(); // whole hours from the keyboard
              setPlaying(false);
              hourStore.set(Math.max(0, Math.min(HOURS, Math.round(hour) + step)));
            }}
          />
          <div className="ticks" aria-hidden="true">
            {TICKS.map((tick) => (
              <span key={tick}>{tick ? `+${tick} h` : "Departure"}</span>
            ))}
          </div>
        </div>
      </div>
      {heatmapError ? (
        <p className="error" role="alert">
          Heatmap unavailable. {heatmapError}{" "}
          <button type="button" className="link" onClick={onRetry}>
            Try again
          </button>
        </p>
      ) : heatmap ? (
        <div className="legend">
          <div className="legend-ramp" style={{ background: RAMP_CSS }} />
          <div className="legend-labels">
            {LEVELS.map(({ name }, level) => (
              <span key={name}>
                {name}
                {thresholds && <small>{level ? `${thresholds[level - 1]}+` : `0 ${unit}`}</small>}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <p className="hint" role="status">
          Loading the 48-hour heatmap…
        </p>
      )}
    </section>
  );
}
