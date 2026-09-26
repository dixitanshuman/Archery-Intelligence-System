import { DASH } from "../lib/format";
import type { MethodId } from "../lib/method";
import { Info } from "./Info";

export function StatTile({ label, value, unit, sub, info }: { label: string; value: string; unit?: string; sub?: string; info?: MethodId }) {
  return (
    <div className="kpi">
      <div className="k">{label}{info && <Info id={info} />}</div>
      <div className="v">{value}{unit && value !== DASH && <small>{unit}</small>}</div>
      {sub && <div className="s">{sub}</div>}
    </div>
  );
}
