import { FILTER_LABELS, type Filter } from "../../netlify/lib/filters";
import { Info } from "./Info";

export function FilterBar({ available, value, onChange }: {
  available: string[]; value: string; onChange: (filter: string) => void;
}) {
  if (available.length <= 1) return null;
  return (
    <div className="filters" role="group" aria-label="Competitions">
      <label>Competitions<Info id="competition-filter" /></label>
      {available.map((f) => (
        <button key={f} type="button" className="pill" aria-pressed={f === value} onClick={() => onChange(f)}>
          {FILTER_LABELS[f as Filter] ?? f}
        </button>
      ))}
    </div>
  );
}
