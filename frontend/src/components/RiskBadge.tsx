import { LEVELS } from "../lib/risk";
import type { Level } from "../types";

export default function RiskBadge({ level }: { level: Level }) {
  const { name, color, ink } = LEVELS[level];
  return (
    <span className="badge" style={{ background: color, color: ink }}>
      {name}
    </span>
  );
}
