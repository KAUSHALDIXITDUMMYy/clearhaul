import type { Heatmap, Place, Plan, TripRequest } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok || !body) {
    throw new Error(body?.error ?? "Something went wrong on the server. Please try again.");
  }
  return body as T;
}

const post = <T>(url: string, body: unknown, signal?: AbortSignal) =>
  request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

const point = ({ lat, lon }: { lat: number; lon: number }) => ({ lat, lon });

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const { results } = await request<{ results: Place[] }>(
    `/api/geocode/?q=${encodeURIComponent(query)}`,
    { signal },
  );
  return results;
}

export const fetchPlan = (trip: TripRequest, signal?: AbortSignal) =>
  post<Plan>(
    "/api/plan/",
    {
      origin: point(trip.origin),
      destination: point(trip.destination),
      departure: trip.departure,
      load_lb: trip.loadLb,
      interval_mi: trip.intervalMi,
    },
    signal,
  );

/** The corridor is described by each route's checkpoints, which is close enough to centre it. */
export const fetchHeatmap = (plan: Plan, signal?: AbortSignal) =>
  post<Heatmap>(
    "/api/heatmap/",
    {
      departure: plan.departure,
      load_lb: plan.load_lb,
      paths: plan.routes.map((route) => route.checkpoints.map(point)),
    },
    signal,
  );
