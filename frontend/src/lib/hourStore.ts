import { useSyncExternalStore } from "react";

/**
 * The forecast hour changes on every animation frame, so it lives outside React
 * state: the map listens directly, and only the slider re-renders.
 */
export interface HourStore {
  get: () => number;
  set: (hour: number) => void;
  subscribe: (listener: () => void) => () => void;
}

export function createHourStore(): HourStore {
  let hour = 0;
  const listeners = new Set<() => void>();
  return {
    get: () => hour,
    set: (next) => {
      if (next === hour) return;
      hour = next;
      listeners.forEach((listener) => listener());
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export const useHour = (store: HourStore) => useSyncExternalStore(store.subscribe, store.get);
