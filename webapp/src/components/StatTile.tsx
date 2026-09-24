import { DASH } from "../lib/format";

export function StatTile({ label, value, unit, sub }: { label: string; value: string; unit?: string; sub?: string }) {
  return (
    <div className="kpi">
      <div className="k">{label}</div>
      <div className="v">{value}{unit && value !== DASH && <small>{unit}</small>}</div>
      {sub && <div className="s">{sub}</div>}
    </div>
  );
}
