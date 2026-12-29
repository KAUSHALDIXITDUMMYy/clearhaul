import { useEffect, useRef } from "react";
import { clock, reading } from "../lib/format";
import type { Route } from "../types";
import RiskBadge from "./RiskBadge";

interface Props {
  route: Route;
  active: number | null;
  onActivate: (index: number | null) => void;
}

export default function CheckpointTable({ route, active, onActivate }: Props) {
  const activeRow = useRef<HTMLTableRowElement>(null);

  useEffect(() => {
    // Keeps the row in view when a checkpoint is picked on the map. On phones the
    // table is below the map, so scrolling to it would push the map off screen.
    if (window.matchMedia("(min-width: 821px)").matches) {
      activeRow.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [active]);

  return (
    <section className="checkpoints">
      <h3>Route {route.id} checkpoints</h3>
      <p className="hint">Weather when you get there. Times are local to each stop.</p>
      <table>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">ETA</th>
            <th scope="col">
              Wind<small>mph</small>
            </th>
            <th scope="col">
              Rain<small>in/hr</small>
            </th>
            <th scope="col">
              Snow<small>in/hr</small>
            </th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((checkpoint, index) => (
            <tr
              key={checkpoint.mile}
              ref={index === active ? activeRow : undefined}
              className={index === active ? "active" : undefined}
              onClick={() => onActivate(index === active ? null : index)}
            >
              <td>
                <button type="button" aria-label={`Show mile ${Math.round(checkpoint.mile)} on the map`}>
                  {Math.round(checkpoint.mile)}
                </button>
              </td>
              <td>{clock(checkpoint.eta, checkpoint.timezone)}</td>
              <td className={checkpoint.wind_level ? "flag" : undefined}>
                {reading(checkpoint.wind_mph, 1)}
              </td>
              <td className={checkpoint.rain_level ? "flag" : undefined}>
                {reading(checkpoint.rain_in_hr, 2)}
              </td>
              <td className={checkpoint.snow_level ? "flag" : undefined}>
                {reading(checkpoint.snow_in_hr, 1)}
              </td>
              <td>
                <RiskBadge level={checkpoint.level} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
