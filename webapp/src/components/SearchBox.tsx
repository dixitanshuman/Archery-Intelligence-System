import { VbfMark } from "./VbfMark";
import { useId, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useDoc } from "../lib/api";
import { matchArchers } from "../lib/search";
import type { SearchIndex } from "../types";

export function SearchBox({ big = false, onPick, placeholder, label }: {
  big?: boolean; onPick?: (id: string) => void; placeholder?: string; label?: string;
}) {
  const { data } = useDoc<SearchIndex>("page", "search");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const uid = useId();
  const results = useMemo(() => (data ? matchArchers(data, query) : []), [data, query]);
  const go = (id: string) => { setQuery(""); if (onPick) onPick(id); else navigate(`/archer/${encodeURIComponent(id)}`); };

  return (
    <div className={`search${big ? " big" : ""}`}>
      <input
        type="search" placeholder={placeholder ?? "Find an archer: name or AAI id"} aria-label={label ?? "Find an archer"}
        role="combobox" aria-expanded={results.length > 0} aria-controls={`${uid}-results`} aria-autocomplete="list"
        aria-activedescendant={results.length > 0 ? `${uid}-option-${active}` : undefined}
        value={query}
        onChange={(e) => { setQuery(e.target.value); setActive(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(i + 1, results.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
          else if (e.key === "Enter" && results[active]) go(results[active].id);
          else if (e.key === "Escape") setQuery("");
        }}
      />
      {results.length > 0 && (
        <ul id={`${uid}-results`} role="listbox">
          {results.map((a, i) => (
            <li key={a.id} role="presentation">
              <button type="button" id={`${uid}-option-${i}`} role="option" aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()} onClick={() => go(a.id)}>
                <span>{a.name}{a.vbf && <VbfMark size={16} />}</span>
                <small>{a.state ? `${a.state} · ` : ""}{a.id}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
