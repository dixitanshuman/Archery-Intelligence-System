import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { CompareHistory } from "../charts/CompareHistory";
import { FilterBar } from "../components/FilterBar";
import { MatchesTable } from "../components/MatchesTable";
import { SearchBox } from "../components/SearchBox";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtGap, fmtPct, fmtScore } from "../lib/format";
import type { ArcherCategory, ArcherDoc, Stats } from "../types";

type Cell = (c: ArcherCategory, s: Stats | undefined) => string;
const ROWS: [string, Cell][] = [
  ["Rating · Final Points", (c) => fmtScore(c.rating?.final_points)],
  ["Best · 12 months", (_c, s) => fmtScore(s?.best_12m?.score)],
  ["Best ever", (_c, s) => fmtScore(s?.best_all?.score)],
  ["Recent average", (_c, s) => fmtScore(s?.recent_avg?.value)],
  ["Trend", (_c, s) => (s?.trend ? `${fmtGap(s.trend.per_year ?? s.trend.observed)}${s.trend.per_year !== null ? "/yr" : ""}` : DASH)],
  ["Consistency", (_c, s) => (s?.consistency ? `±${fmtScore(s.consistency.sd)}` : DASH)],
  ["Qual. arrow avg", (_c, s) => fmtArrow(s?.qual_arrow_avg?.value)],
  ["Gap to leader", (_c, s) => fmtGap(s?.gap?.leader)],
  ["vs top 8", (_c, s) => fmtGap(s?.gap?.top8)],
  ["Elimination win %", (_c, s) => (s?.elimination?.win_pct != null ? `${fmtPct(s.elimination.win_pct)}%` : DASH)],
  ["Round robin win %", (_c, s) => (s?.round_robin?.win_pct != null ? `${fmtPct(s.round_robin.win_pct)}%` : DASH)],
  ["Competitions", (_c, s) => (s ? String(s.competitions) : DASH)],
];

function Picker({ label, doc, loading, onPick, onClear }: {
  label: string; doc: ArcherDoc | undefined; loading: boolean; onPick: (id: string) => void; onClear: () => void;
}) {
  return (
    <div className="picker">
      <div className="k">{label}</div>
      {loading ? <p className="muted">Loading…</p> : doc ? (
        <div className="picked">
          <Link to={`/archer/${doc.aai_id}`}>{doc.name}</Link>{doc.vbf && <span className="tag vbf">VBF</span>}
          <span className="muted">{doc.aai_id}{doc.state ? ` · ${doc.state}` : ""}</span>
          <button type="button" className="link" onClick={onClear}>Change</button>
        </div>
      ) : <SearchBox onPick={onPick} placeholder="Choose an archer: name or AAI id" label={`Choose ${label}`} />}
    </div>
  );
}

export function Compare() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? undefined;
  const b = params.get("b") ?? undefined;
  const docA = useDoc<ArcherDoc>("archer", a);
  const docB = useDoc<ArcherDoc>("archer", b);
  const A = a ? docA.data : undefined;
  const B = b ? docB.data : undefined;

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  const common = A && B ? A.categories.filter((c) => B.categories.some((d) => d.key === c.key)) : [];
  const catA = common.find((c) => c.key === params.get("cat")) ?? common[0];
  const catB = catA && B ? B.categories.find((c) => c.key === catA.key) : undefined;
  const filters = catA && catB ? catA.filters.filter((f) => catB.filters.includes(f)) : [];
  const requested = params.get("filter") ?? "all";
  const filter = filters.includes(requested) ? requested : "all";
  const between = useMemo(
    () => (catA && B ? catA.matches.filter((m) => m.opponent_id === B.aai_id) : []),
    [catA, B],
  );
  const record = catA && B ? catA.h2h?.[B.aai_id] : undefined;

  return (
    <>
      <section className="board-head">
        <h1>Compare</h1>
        <p>Two archers in the same category, side by side. The rating ignores the competition filter; every other number follows it.</p>
      </section>
      <section className="row2 even">
        <div className="card"><Picker label="Archer A" doc={A} loading={!!a && docA.loading} onPick={(id) => update({ a: id, cat: null, filter: null })} onClear={() => update({ a: null, cat: null, filter: null })} /></div>
        <div className="card"><Picker label="Archer B" doc={B} loading={!!b && docB.loading} onPick={(id) => update({ b: id, cat: null, filter: null })} onClear={() => update({ b: null, cat: null, filter: null })} /></div>
      </section>
      {(docA.error || docB.error) && <p className="problem">One of these archers couldn't be loaded.</p>}
      {A && B && A.aai_id === B.aai_id && <p className="problem">Choose two different archers.</p>}
      {A && B && A.aai_id !== B.aai_id && !catA && <p className="problem">{A.name} and {B.name} have no category in common.</p>}
      {A && B && catA && catB && A.aai_id !== B.aai_id && (
        <>
          {common.length > 1 && (
            <div className="tabs" role="group" aria-label="Categories">
              {common.map((c) => (
                <button key={c.key} type="button" className="pill" aria-pressed={c.key === catA.key}
                  onClick={() => update({ cat: c.key, filter: null })}>{c.label}</button>
              ))}
            </div>
          )}
          <FilterBar available={filters} value={filter} onChange={(f) => update({ filter: f === "all" ? null : f })} />
          <section className="row2 even">
            <div className="card">
              <h3>Headline numbers</h3>
              <p className="sub">{catA.label}</p>
              <div className="table-wrap">
                <table aria-label="Headline numbers">
                  <thead><tr><th scope="col">Number</th><th scope="col" className="n">{A.name}</th><th scope="col" className="n">{B.name}</th></tr></thead>
                  <tbody>
                    {ROWS.map(([label, cell]) => (
                      <tr key={label}><th scope="row">{label}</th><td className="n">{cell(catA, catA.stats[filter])}</td><td className="n">{cell(catB, catB.stats[filter])}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <h3>Head to head</h3>
              <p className="sub">{A.name}'s record against {B.name} in {catA.label}, every competition type · walkovers not counted</p>
              {record ? (
                <div className="facts3">
                  <div><strong>{record.national[0]}–{record.national[1]}</strong><span>national</span></div>
                  <div><strong>{record.international[0]}–{record.international[1]}</strong><span>international</span></div>
                </div>
              ) : <p className="empty">They have not met in a match on record.</p>}
            </div>
          </section>
          <section className="row1">
            <div className="card">
              <h3>Score history</h3>
              <div className="legend">
                <span><i className="lg-line" />{A.name}</span>
                <span><i className="lg-lead" />{B.name}</span>
              </div>
              <CompareHistory a={catA.results} b={catB.results} names={[A.name, B.name]} filter={filter} />
            </div>
          </section>
          {between.length > 0 && (
            <section className="row1">
              <div className="card">
                <h3>Their matches</h3>
                <p className="sub">Newest first, from {A.name}'s side</p>
                <MatchesTable key={`${catA.key}:${filter}:${B.aai_id}`} matches={between} filter={filter} cat={catA.key} />
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
