import { Fragment, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Info } from "../components/Info";
import { Places } from "../components/SquadRanking";
import { VbfMark } from "../components/VbfMark";
import { useDoc } from "../lib/api";
import { DASH, MONTHS, fmtDate } from "../lib/format";
import { RANK_CATEGORIES, editionOn, editions, fmtRankPoints, positionLabel, rankingAt, today, type RankRow, type Scope } from "../lib/nationalRanking";
import type { NationalRankingDoc } from "../types";

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const monthYear = (iso: string): string => `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;

/** Every event behind one archer's total, the counted ones first. */
export function Working({ row }: { row: RankRow }) {
  return (
    <table className="mini nr-working" aria-label={`Events behind ${row.name}'s points`}>
      <thead><tr><th>Event</th><th>Finished</th><th className="n">Points</th><th className="n">Period</th><th className="n">Worth</th><th /></tr></thead>
      <tbody>
        {row.events.map((e) => (
          <tr key={`${e.event.competition_id}:${e.event.level}`} className={e.counts ? undefined : "nr-dropped"}>
            <td title={e.event.competition}>
              <Link to={`/competitions/${e.event.competition_id.replace("n:", "")}`}>{e.event.short}</Link>
              <span className="calc">{e.event.level} · {monthYear(e.event.ended)}</span>
            </td>
            <td>{positionLabel(e.position)}{e.event.estimated && e.position >= 5 && e.position <= 8 && <span className="calc">estimated</span>}</td>
            <td className="n">{fmtRankPoints(e.raw)}</td>
            <td className="n">× {e.multiplier}</td>
            <td className="n"><b>{fmtRankPoints(e.points)}</b></td>
            <td className="muted">{e.counts ? "counts" : "outside the best four"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function NationalRanking() {
  const { data, error, loading } = useDoc<NationalRankingDoc>("page", "national-ranking");
  const [params, setParams] = useSearchParams();
  const [open, setOpen] = useState<string | null>(null);
  if (loading) return <div className="loading">Loading the AAI Ranking…</div>;
  if (error || !data) {
    return <div className="problem">{error === "not_found" ? "The AAI Ranking hasn't been published yet." : "The AAI Ranking couldn't be loaded. Try again in a minute."}</div>;
  }

  const set = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) { if (v === null) next.delete(k); else next.set(k, v); }
    setParams(next, { replace: true });
  };
  const now = today();
  const category = RANK_CATEGORIES.find((c) => c.key === params.get("cat")) ?? RANK_CATEGORIES[0];
  // The AAI's own list is the default; "Last 24 months" applies the rule across the whole archive.
  const scope: Scope = params.get("rule") === "full" ? "full" : "aai";
  const all = editions(data, now, scope);
  const asked = params.get("date");
  const day = asked && DAY.test(asked) && asked <= now ? asked : now;
  const edition = editionOn(all, day);
  const at = edition ? all.indexOf(edition) : -1;
  const previous = at > 0 ? all[at - 1] : null;
  const rows = edition ? rankingAt(data, category.key, edition, scope) : [];
  const before = new Map(previous ? rankingAt(data, category.key, previous, scope).map((r) => [r.id, r.rank]) : []);
  const vbf = new Set(data.vbf);
  const onlyVbf = params.get("vbf") === "1";
  const query = (params.get("q") ?? "").trim().toLowerCase();
  const shown = rows.filter((r) => (!onlyVbf || vbf.has(r.id)) && (!query || `${r.name} ${r.state ?? ""} ${r.id}`.toLowerCase().includes(query)));
  const step = (to: string | undefined) => { if (to) set({ date: to === all[all.length - 1] ? null : to }); };

  return (
    <>
      <section className="board-head">
        <h1>AAI Ranking</h1>
        <p>
          The Indian Archery ranking rule applied to every month since September 2024: the best four results of the last two
          years, all age levels together. Pick a date to see the list as it stood that day.
        </p>
      </section>
      <div className="filters" role="group" aria-label="Category">
        {RANK_CATEGORIES.map((c) => (
          <button key={c.key} type="button" className="pill" aria-pressed={c.key === category.key}
            onClick={() => { setOpen(null); set({ cat: c.key === "RM" ? null : c.key }); }}>{c.label}</button>
        ))}
      </div>
      <div className="filters">
        <label htmlFor="nr-date">Ranking on</label>
        <button type="button" className="pill" aria-label="Previous month's ranking" disabled={at <= 0} onClick={() => step(all[at - 1])}>◀</button>
        <input id="nr-date" type="date" value={day} min={all[0]} max={now}
          onChange={(e) => { if (DAY.test(e.target.value)) set({ date: e.target.value >= now ? null : e.target.value }); }} />
        <button type="button" className="pill" aria-label="Next month's ranking" disabled={at < 0 ? all.length === 0 : at === all.length - 1}
          onClick={() => step(all[at + 1])}>▶</button>
        <span className="sf-sep" aria-hidden="true" />
        <label id="nr-rule">Counting</label>
        <div className="switch nr-inline" role="group" aria-labelledby="nr-rule">
          <button type="button" className="pill" aria-pressed={scope === "aai"} onClick={() => set({ rule: null })}>AAI Ranking</button>
          <button type="button" className="pill" aria-pressed={scope === "full"} onClick={() => set({ rule: "full" })}>Last 24 months</button>
        </div>
      </div>
      <section className="row1">
        <div className="card board-card">
          <h3>{category.label}<Info id="national-ranking" /></h3>
          <p className="sub">
            {edition ? <>Ranking of {fmtDate(edition)}{all[at + 1] ? `, in force until ${fmtDate(all[at + 1])}` : ", the current one"} · {rows.length} archers</>
              : <>No ranking yet on {fmtDate(day)}{all.length > 0 && `: the first is ${fmtDate(all[0])}`}</>}
            {scope === "full" && edition && edition < "2026-08-01" && " · results before August 2024 aren't in the archive, so this list counts fewer than 24 months"}
          </p>
          <div className="nr-tools">
            <button type="button" className="pill" aria-pressed={onlyVbf} onClick={() => set({ vbf: onlyVbf ? null : "1" })}>VBF squad only</button>
            <input type="search" placeholder="Find an archer or state" aria-label="Find an archer or state" value={params.get("q") ?? ""}
              onChange={(e) => set({ q: e.target.value || null })} />
          </div>
          {shown.length === 0 ? <p className="empty">Nobody on this list matches.</p> : (
            <div className="table-wrap">
              <table className="nr-table" aria-label={`${category.label} AAI Ranking`}>
                <thead><tr><th className="n">Rank</th><th className="n">Change</th><th>Archer</th><th className="n">Points</th><th>Best four results</th></tr></thead>
                <tbody>
                  {shown.map((r) => {
                    const was = before.get(r.id);
                    const isOpen = open === r.id;
                    return (
                      <Fragment key={r.id}>
                        <tr className={vbf.has(r.id) ? "me" : undefined}>
                          <td className="n nr-rank">{r.rank}</td>
                          <td className="n">{previous === null ? DASH : was === undefined ? <span className="mv new">new</span> : <Places gained={was - r.rank} />}</td>
                          <td>
                            {r.id.startsWith("?") ? r.name : <Link to={`/archer/${r.id}`}>{r.name}</Link>}
                            {vbf.has(r.id) && <VbfMark />}
                            <div className="dt">{r.state ?? (r.id.startsWith("?") ? "no AAI id on record" : DASH)}</div>
                          </td>
                          <td className="n"><b>{fmtRankPoints(r.points)}</b></td>
                          <td>
                            <button type="button" className="nr-open" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : r.id)}>
                              {r.events.filter((e) => e.counts).map((e) => (
                                <span key={`${e.event.competition_id}:${e.event.level}`} className="nr-chip">
                                  <b>{fmtRankPoints(e.points)}</b> {e.event.short}{/Nationals|Games/.test(e.event.short) ? "" : ` ${e.event.level}`}, {monthYear(e.event.ended)}
                                </span>
                              ))}
                              <span className="nr-more">{isOpen ? "Hide" : "Working"}</span>
                            </button>
                          </td>
                        </tr>
                        {isOpen && <tr className="nr-detail"><td colSpan={5}><Working row={r} /></td></tr>}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
