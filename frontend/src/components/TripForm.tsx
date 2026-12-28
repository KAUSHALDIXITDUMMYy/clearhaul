import { useState } from "react";
import { searchPlaces } from "../api";
import { browserZone, toInputValue } from "../lib/format";
import type { Interval, Place, TripRequest } from "../types";
import PlaceInput from "./PlaceInput";

interface Props {
  loading: boolean;
  error: string;
  onSubmit: (trip: TripRequest) => void;
}

interface Stop {
  text: string;
  place: Place | null;
}

const INTERVALS: Interval[] = [10, 25, 50];
const DAY_MS = 86_400_000;

const EXAMPLE = {
  origin: { label: "Denver, Colorado", lat: 39.73924, lon: -104.98486 },
  destination: { label: "Chicago, Illinois", lat: 41.87556, lon: -87.62442 },
  load: "42000",
};

const asStop = (place: Place): Stop => ({ text: place.label, place });

/** Uses the picked suggestion, or the best match for whatever was typed. */
async function resolve(stop: Stop): Promise<Place> {
  if (stop.place) return stop.place;
  const [match] = await searchPlaces(stop.text.trim());
  if (!match) throw new Error(`No place found for “${stop.text}”. Try adding the state.`);
  return match;
}

export default function TripForm({ loading, error, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Stop>({ text: "", place: null });
  const [destination, setDestination] = useState<Stop>({ text: "", place: null });
  const [departure, setDeparture] = useState(() => toInputValue(new Date()));
  const [load, setLoad] = useState("");
  const [interval, setInterval] = useState<Interval>(25);
  const [placeError, setPlaceError] = useState("");
  const [resolving, setResolving] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setPlaceError("");
    setResolving(true);
    try {
      const [from, to] = await Promise.all([resolve(origin), resolve(destination)]);
      setOrigin(asStop(from));
      setDestination(asStop(to));
      onSubmit({
        origin: from,
        destination: to,
        departure: new Date(departure).toISOString(),
        loadLb: Number(load),
        intervalMi: interval,
      });
    } catch (reason) {
      setPlaceError((reason as Error).message);
    } finally {
      setResolving(false);
    }
  };

  const busy = loading || resolving;
  const message = placeError || error;
  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput
        label="From"
        placeholder="City or address"
        text={origin.text}
        onChange={(text, place) => setOrigin({ text, place })}
      />
      <PlaceInput
        label="To"
        placeholder="City or address"
        text={destination.text}
        onChange={(text, place) => setDestination({ text, place })}
      />
      <div className="field-row">
        <div className="field">
          <label htmlFor="departure">
            Departure <span className="hint">{browserZone()}</span>
          </label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            min={toInputValue(new Date(Date.now() - 3_000_000))}
            max={toInputValue(new Date(Date.now() + 10 * DAY_MS))}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field load">
          <label htmlFor="load">
            Load <span className="hint">lb</span>
          </label>
          <input
            id="load"
            type="number"
            required
            min={0}
            max={80000}
            step="any"
            inputMode="numeric"
            placeholder="42000"
            value={load}
            onChange={(event) => setLoad(event.target.value)}
          />
        </div>
      </div>
      <fieldset className="field">
        <legend>Check weather every</legend>
        <div className="segmented">
          {INTERVALS.map((value) => (
            <label key={value}>
              <input
                type="radio"
                name="interval"
                checked={interval === value}
                onChange={() => setInterval(value)}
              />
              <span>{value} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button className="primary" type="submit" disabled={busy}>
        {busy ? "Checking routes and weather…" : "Compare routes"}
      </button>
      {!origin.text && !destination.text && (
        <button
          className="link"
          type="button"
          onClick={() => {
            setOrigin(asStop(EXAMPLE.origin));
            setDestination(asStop(EXAMPLE.destination));
            setLoad(EXAMPLE.load);
          }}
        >
          Fill in an example: Denver to Chicago, 42,000 lb
        </button>
      )}
      {message && (
        <p className="error" role="alert">
          {message}
        </p>
      )}
    </form>
  );
}
