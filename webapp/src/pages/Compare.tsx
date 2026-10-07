import { VbfMark } from "../components/VbfMark";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { AgeDuo } from "../charts/AgeCurve";
import { CompareHistory } from "../charts/CompareHistory";
import { FilterBar } from "../components/FilterBar";
import { Info } from "../components/Info";
import { SearchBox } from "../components/SearchBox";
import { useDoc } from "../lib/api";
import { betterSide, type Direction } from "../lib/compare";
import { DASH, fmtArrow, fmtDate, fmtGap, fmtPct, fmtScore, roundLabel } from "../lib/format";
import type { MethodId } from "../lib/method";
import type { ArcherCategory, ArcherDoc, Stats } from "../types";

type Cell = (c: ArcherCategory, s: Stats | undefined) => string;
type Value = (c: ArcherCategory, s: Stats | undefined) => number | null | undefined;
interface Row { label: string; show: Cell; value: Value; better: Direction; info: MethodId }
/** Higher is better except Standard Deviation (a smaller spread); Competitions is a count, not a merit.
 *  Trend compares only per-year rates: an observed change is a different measure. The row says "(pts/yr)" because
 *  the archer page's Trend tile is a different statistic (year-on-year change in the mean score). */
const ROWS: Row[] = [
  { label: "Rating · Final Points", show: (c) => fmtScore(c.rating?.final_points), value: (c) => c.rating?.final_points, better: "high", info: "rating" },
  { label: "Best · 12 months", show: (_c, s) => fmtScore(s?.best_12m?.score), value: (_c, s) => s?.best_12m?.score, better: "high", info: "best" },
  { label: "Best ever", show: (_c, s) => fmtScore(s?.best_all?.score), value: (_c, s) => s?.best_all?.score, better: "high", info: "best" },
  { label: "Recent average", show: (_c, s) => fmtScore(s?.recent_avg?.value), value: (_c, s) => s?.recent_avg?.value, better: "high", info: "recent-average" },
  { label: "Trend (pts/yr)", show: (_c, s) => (s?.trend ? `${fmtGap(s.trend.per_year ?? s.trend.observed)}${s.trend.per_year !== null ? "/yr" : ""}` : DASH),
    value: (_c, s) => s?.trend?.per_year, better: "high", info: "trend" },
  { label: "Standard Deviation", show: (_c, s) => (s?.consistency ? `±${fmtScore(s.consistency.sd)}` : DASH), value: (_c, s) => s?.consistency?.sd, better: "low", info: "standard-deviation" },
  { label: "Qual. arrow avg", show: (_c, s) => fmtArrow(s?.qual_arrow_avg?.value), value: (_c, s) => s?.qual_arrow_avg?.value, better: "high", info: "arrow-average" },
  { label: "Gap to leader", show: (_c, s) => fmtGap(s?.gap?.leader), value: (_c, s) => s?.gap?.leader, better: "high", info: "gap-to-leader" },
  { label: "Gap to Top 8", show: (_c, s) => fmtGap(s?.gap?.top8), value: (_c, s) => s?.gap?.top8, better: "high", info: "vs-top-8" },
  { label: "Elimination win %", show: (_c, s) => (s?.elimination?.win_pct != null ? `${fmtPct(s.elimination.win_pct)}%` : DASH),
    value: (_c, s) => s?.elimination?.win_pct, better: "high", info: "elimination" },
  { label: "Round robin win %", show: (_c, s) => (s?.round_robin?.win_pct != null ? `${fmtPct(s.round_robin.win_pct)}%` : DASH),
    value: (_c, s) => s?.round_robin?.win_pct, better: "high", info: "round-robin" },
  { label: "Competitions", show: (_c, s) => (s ? String(s.competitions) : DASH), value: () => null, better: null, info: "counted" },
];

function Picker({ label, doc, loading, onPick, onClear }: {
  label: string; doc: ArcherDoc | undefined; loading: boolean; onPick: (id: string) => void; onClear: () => void;
}) {
  return (
    <div className="picker">
      <div className="k">{label}</div>
      {loading ? <p className="muted">Loading…</p> : doc ? (
        <div className="picked">
          <Link to={`/archer/${doc.aai_id}`}>{doc.name}</Link>{doc.vbf && <VbfMark />}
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
              <h3>Headline numbers<Info id="head-to-head" /></h3>
              <p className="sub">{catA.label}</p>
              <div className="table-wrap">
                <table aria-label="Headline numbers">
                  <thead><tr><th scope="col">Number</th><th scope="col" className="n">{A.name}</th><th scope="col" className="n">{B.name}</th></tr></thead>
                  <tbody>
                    {ROWS.map((row) => {
                      const sa = catA.stats[filter];
                      const sb = catB.stats[filter];
                      const side = betterSide(row.value(catA, sa), row.value(catB, sb), row.better);
                      return (
                        <tr key={row.label}>
                          <th scope="row">{row.label}<Info id={row.info} /></th>
                          <td className={side === "a" ? "n better" : "n"}>{row.show(catA, sa)}{side === "a" && <span className="vh"> (better)</span>}</td>
                          <td className={side === "b" ? "n better" : "n"}>{row.show(catB, sb)}{side === "b" && <span className="vh"> (better)</span>}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <h3>Head to head<Info id="head-to-head" /></h3>
              <p className="sub">{A.name}'s record against {B.name} in {catA.label}, every competition type · walkovers not counted</p>
              {record ? (
                <div className="facts3">
                  {record.total && <div className="h2h-total"><strong>{record.total[0]}–{record.total[1]}</strong><span>total</span></div>}
                  <div><strong>{record.national[0]}–{record.national[1]}</strong><span>national</span></div>
                  <div><strong>{record.international[0]}–{record.international[1]}</strong><span>international</span></div>
                </div>
              ) : <p className="empty">They have not met in a match on record.</p>}
              {between.length > 0 && (
                <ul className="h2h-list" aria-label="Their meetings, newest first">
                  {between.map((m, i) => (
                    <li key={`${m.competition_id}:${m.round}:${i}`}>
                      <div className="hc">
                        {m.archive === "national"
                          ? <Link to={`/competitions/${m.competition_id.replace("n:", "")}`}>{m.competition}</Link>
                          : <span className="cn">{m.competition}</span>}
                        <div className="dt">{fmtDate(m.day)} · {roundLabel(m.round)}</div>
                      </div>
                      <div className="hs">
                        {m.walkover ? <span className="muted">walkover</span>
                          : m.score_for !== null && m.score_against !== null ? <b>{m.score_for}–{m.score_against}</b> : DASH}
                        {m.shoot_off && <span className="calc" title="Decided by a shoot-off">SO</span>}
                        <div className={`hw ${m.won ? "a" : "b"}`}>{(m.won ? A.name : B.name).split(" ").slice(-1)[0]} won</div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
          {catA.age_curve && catB.age_curve && (
            <section className="row1">
              <div className="card">
                <h3>Age and score<Info id="age-curve" /></h3>
                <p className="sub">Qualification score by age, averaged per year of age · faint dots are single rounds · {catA.label}</p>
                <div className="legend">
                  <span><i className="lg-line" />{A.name}</span>
                  <span><i className="lg-lead" />{B.name}</span>
                </div>
                <AgeDuo a={{ name: A.name, ...catA.age_curve }} b={{ name: B.name, ...catB.age_curve }} />
              </div>
            </section>
          )}
          <section className="row1">
            <div className="card">
              <h3>Score history<Info id="score-history" /></h3>
              <div className="legend">
                <span><i className="lg-line" />{A.name}</span>
                <span><i className="lg-lead" />{B.name}</span>
              </div>
              <CompareHistory a={catA.results} b={catB.results} names={[A.name, B.name]} filter={filter} />
            </div>
          </section>
        </>
      )}
    </>
  );
}
