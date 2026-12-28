import { LEVELS, levelName } from "../lib/risk";
import type { Route } from "../types";

/** The route drawn as a straight bar, start to finish, coloured by risk. */
export default function RiskStrip({ route, longestMi }: { route: Route; longestMi: number }) {
  const { checkpoints, distance_mi } = route;
  // Each checkpoint covers the road halfway to its neighbours, as in the scoring.
  const edges = checkpoints.map((checkpoint, i) =>
    i ? (checkpoints[i - 1].mile + checkpoint.mile) / 2 : 0,
  );
  const summary = route.miles_by_level
    .map((miles, level) => (miles ? `${Math.round(miles)} miles ${levelName(level as 0)}` : ""))
    .filter(Boolean)
    .join(", ");
  return (
    <svg
      className="strip"
      viewBox={`0 0 ${longestMi} 10`}
      preserveAspectRatio="none"
      shapeRendering="crispEdges"
      role="img"
      aria-label={`Risk along route ${route.id}: ${summary}`}
    >
      {checkpoints.map((checkpoint, i) => (
        <rect
          key={checkpoint.mile}
          x={edges[i]}
          width={(edges[i + 1] ?? distance_mi) - edges[i]}
          height="10"
          fill={LEVELS[checkpoint.level].color}
        />
      ))}
    </svg>
  );
}
