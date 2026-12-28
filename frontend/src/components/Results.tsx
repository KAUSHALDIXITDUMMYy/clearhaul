import { clock, duration, miles } from "../lib/format";
import { LEVELS } from "../lib/risk";
import type { Plan, Route } from "../types";
import CheckpointTable from "./CheckpointTable";
import RiskBadge from "./RiskBadge";
import RiskStrip from "./RiskStrip";

interface Props {
  plan: Plan;
  selected: Route;
  activeCheckpoint: number | null;
  onSelectRoute: (id: string) => void;
  onActivateCheckpoint: (index: number | null) => void;
}

const arrival = (route: Route) => clock(route.arrival, route.checkpoints.at(-1)!.timezone);

/** The verdict, drawn as a highway guide sign (green) or a warning sign (red). */
function Verdict({ plan }: { plan: Plan }) {
  const best = plan.routes.find((route) => route.id === plan.recommended_id)!;
  if (!plan.travelable) {
    return (
      <section className="sign stop" aria-label="Recommendation">
        <h2>Don’t leave at this time</h2>
        <p>
          Every route has No travel conditions. Route {best.id} has the least:{" "}
          {best.worst_reason} near mile {Math.round(best.worst_mile)}. Try a later departure
          {plan.load_lb > 30000 ? " or a lighter load" : ""}.
        </p>
      </section>
    );
  }
  return (
    <section className="sign" aria-label="Recommendation">
      <h2>
        <span className="route-letter">{best.id}</span> Take {best.name}
      </h2>
      <p className="sign-facts">
        <span>{miles(best.distance_mi)}</span>
        <span>{duration(best.duration_s)}</span>
        <span>Arrive {arrival(best)}</span>
      </p>
      <p>{plan.reason}</p>
    </section>
  );
}

function RouteCard({ route, plan, selected, onSelect }: {
  route: Route;
  plan: Plan;
  selected: boolean;
  onSelect: () => void;
}) {
  const longest = Math.max(...plan.routes.map((r) => r.distance_mi));
  const risky = route.miles_by_level
    .map((value, level) => ({ value, level }))
    .filter(({ value, level }) => level > 0 && value > 0)
    .reverse();
  return (
    <button type="button" className="route-card" aria-pressed={selected} onClick={onSelect}>
      <span className="route-head">
        <span className="route-letter">{route.id}</span>
        <span className="route-name">{route.name}</span>
        <RiskBadge level={route.worst_level} />
      </span>
      <RiskStrip route={route} longestMi={longest} />
      <span className="route-facts">
        <span>{duration(route.duration_s)}</span>
        <span>{miles(route.distance_mi)}</span>
        <span>Avg risk {route.average_risk.toFixed(1)} of 4</span>
      </span>
      <span className="route-summary">
        {risky.length === 0
          ? "Low risk the whole way."
          : `${risky.map((r) => `${miles(r.value)} ${LEVELS[r.level].name}`).join(", ")}. Worst: ${
              route.worst_reason
            } near mile ${Math.round(route.worst_mile)}.`}
      </span>
      <span className="route-summary">Arrives {arrival(route)}</span>
    </button>
  );
}

export default function Results(props: Props) {
  const { plan, selected, activeCheckpoint, onSelectRoute, onActivateCheckpoint } = props;
  const ranked = [...plan.routes].sort((a, b) => a.rank - b.rank);
  return (
    <div className="results">
      <Verdict plan={plan} />
      {plan.notices.map((notice) => (
        <p className="notice" key={notice}>
          {notice}
        </p>
      ))}
      <section className="routes" aria-label="Route options, best first">
        {ranked.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            plan={plan}
            selected={route.id === selected.id}
            onSelect={() => onSelectRoute(route.id)}
          />
        ))}
      </section>
      <CheckpointTable route={selected} active={activeCheckpoint} onActivate={onActivateCheckpoint} />
    </div>
  );
}
