import { useCallback, useEffect, useRef, useState } from "react";
import { fetchHeatmap, fetchPlan } from "./api";
import MapView from "./components/MapView";
import Results from "./components/Results";
import Timeline from "./components/Timeline";
import TripForm from "./components/TripForm";
import { createHourStore } from "./lib/hourStore";
import type { HeatLayer, Heatmap, Plan, TripRequest } from "./types";

type HeatmapState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: Heatmap };

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [heatmap, setHeatmap] = useState<HeatmapState>({ status: "loading" });
  const [selectedId, setSelectedId] = useState("");
  const [layer, setLayer] = useState<HeatLayer>("risk");
  const [activeCheckpoint, setActiveCheckpoint] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [hourStore] = useState(createHourStore);
  const stageRef = useRef<HTMLElement>(null);
  const requestRef = useRef<AbortController | null>(null);

  useEffect(() => () => requestRef.current?.abort(), []);

  const loadHeatmap = useCallback(async (forPlan: Plan) => {
    const signal = requestRef.current?.signal;
    setHeatmap({ status: "loading" });
    try {
      const data = await fetchHeatmap(forPlan, signal);
      if (!signal?.aborted) setHeatmap({ status: "ready", data });
    } catch (reason) {
      if (!signal?.aborted) setHeatmap({ status: "error", message: (reason as Error).message });
    }
  }, []);

  const submit = useCallback(
    async (trip: TripRequest) => {
      requestRef.current?.abort();
      const { signal } = (requestRef.current = new AbortController());
      setLoading(true);
      setError("");
      try {
        const next = await fetchPlan(trip, signal);
        if (signal.aborted) return;
        hourStore.set(0);
        setPlan(next);
        setSelectedId(next.recommended_id);
        setActiveCheckpoint(null);
        void loadHeatmap(next); // routes show straight away; the heatmap follows
      } catch (reason) {
        if (!signal.aborted) setError((reason as Error).message);
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    },
    [hourStore, loadHeatmap],
  );

  useEffect(() => {
    // On phones the form fills the first screen, so bring the answer into view.
    if (plan && window.matchMedia("(max-width: 820px)").matches) {
      stageRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [plan]);

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id);
    setActiveCheckpoint(null);
  }, []);

  const selected = plan?.routes.find((route) => route.id === selectedId) ?? null;
  const heatmapData = heatmap.status === "ready" ? heatmap.data : null;

  return (
    <div className="app">
      <aside className="panel">
        <header className="brand">
          <img src="/favicon.svg" alt="" width="32" height="32" />
          <h1>ClearHaul</h1>
        </header>
        <TripForm loading={loading} error={error} onSubmit={submit} />
        {plan && selected && (
          <Results
            plan={plan}
            selected={selected}
            activeCheckpoint={activeCheckpoint}
            onSelectRoute={selectRoute}
            onActivateCheckpoint={setActiveCheckpoint}
          />
        )}
      </aside>
      <main className="stage" ref={stageRef}>
        <MapView
          plan={plan}
          heatmap={heatmapData}
          layer={layer}
          selectedId={selectedId}
          activeCheckpoint={activeCheckpoint}
          hourStore={hourStore}
          onSelectRoute={selectRoute}
          onActivateCheckpoint={setActiveCheckpoint}
        />
        {plan && selected && (
          <Timeline
            plan={plan}
            route={selected}
            heatmap={heatmapData}
            heatmapError={heatmap.status === "error" ? heatmap.message : ""}
            layer={layer}
            hourStore={hourStore}
            onLayerChange={setLayer}
            onRetry={() => void loadHeatmap(plan)}
          />
        )}
      </main>
    </div>
  );
}
