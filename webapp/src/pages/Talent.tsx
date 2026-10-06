import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Info } from "../components/Info";
import { VbfMark } from "../components/VbfMark";
import { useDoc } from "../lib/api";
import { DASH, fmtGap, fmtScore, ordinal, worldLevel } from "../lib/format";
import type { TalentDoc, TalentFlag, TalentRow } from "../types";

const EVENTS = [["all", "All events"], ["RM70", "RM 70"], ["RM60", "RM 60"], ["RW70", "RW 70"], ["RW60", "RW 60"], ["CM50", "CM"], ["CW50", "CW"]] as const;
const AGES = [["all", "Under 21"], ["u18", "Under 18"], ["18", "18–20"]] as const;
const SORTS = [["rating", "Rating"], ["age_pct", "Top for age"], ["trend", "Rising"]] as const;
type Sort = (typeof SORTS)[number][0];
const FLAG_LABEL: Record<TalentFlag, string> = { world: "World level", top_for_age: "Top for age", rising: "Rising" };
const PAGE = 40;

/** Display order only: highest first, blanks last. */
export function talentOrder(rows: TalentRow[], sort: Sort): TalentRow[] {
  const v = (r: TalentRow) => (sort === "rating" ? r.rating : sort === "age_pct" ? r.age_pct : r.trend);
  return [...rows].sort((a, b) => {
    const x = v(a), y = v(b);
    if (x === y) return b.rating - a.rating || a.name.localeCompare(b.name);
    if (x === null) return 1;
    if (y === null) return -1;
    return y - x;
  });
}

/** A stable spread within an age column, so archers of one age don't sit on one line. */
function jitter(id: string): number {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return (h % 1000) / 1000 - 0.5;
}

/** The card that follows the pointer over the map: who, how good for their age, how fast they're rising. */
function HoverCard({ r, x, y, flip }: { r: TalentRow; x: number; y: number; flip: boolean }) {
  return (
    <div className={`tm-card${flip ? " flip" : ""}`} style={{ left: x, top: y }} role="tooltip">
      <div className="tmc-head">
        <div>
          <div className="tmc-name">{r.name}{r.vbf && <VbfMark size={16} />}</div>
          <div className="tmc-sub">{r.age} years{r.state ? ` · ${r.state}` : ""} · {r.label}</div>
        </div>
        <div className="tmc-rating"><strong>{fmtScore(r.rating)}</strong><span>rating</span></div>
      </div>
      <div className="tmc-level">{worldLevel(r.rating)}</div>
      <dl className="tmc-stats">
        <div><dt>For their age</dt><dd>{r.age_rank !== null ? `${ordinal(r.age_rank)} of ${r.peers}` : DASH}</dd></div>
        <div><dt>Best · 12 mo</dt><dd>{fmtScore(r.best)}</dd></div>
        <div><dt>Trend</dt><dd className={r.trend !== null && r.trend > 0 ? "up" : r.trend !== null && r.trend < 0 ? "down" : ""}>
          {r.trend !== null ? `${fmtGap(r.trend)}/yr` : DASH}</dd></div>
        <div><dt>Form</dt><dd className={r.rise !== null && r.rise > 0 ? "up" : r.rise !== null && r.rise < 0 ? "down" : ""}>
          {r.rise !== null ? `${r.rise > 0 ? "▲" : r.rise < 0 ? "▼" : "▬"} ${fmtGap(r.rise)}` : DASH}</dd></div>
      </dl>
      {r.flags.length > 0 && <div className="tmc-flags">{r.flags.map((f) => <span key={f} className={`tflag ${f}`}>{FLAG_LABEL[f]}</span>)}</div>}
      <div className="tmc-hint">Click to open their page</div>
    </div>
  );
}

function TalentMap({ rows }: { rows: TalentRow[] }) {
  const navigate = useNavigate();
  const [hover, setHover] = useState<{ r: TalentRow; x: number; y: number; flip: boolean } | null>(null);
  if (rows.length === 0) return <p className="empty">No archer matches these filters.</p>;
  const pointAt = (e: React.MouseEvent, r: TalentRow) => {
    // The card sits in the map's frame (outside its scroller, which would clip it) and stays within it.
    const box = (e.currentTarget as SVGElement).ownerSVGElement!.parentElement!.parentElement!.getBoundingClientRect();
    const x = e.clientX - box.left;
    const y = Math.min(Math.max(e.clientY - box.top, 115), Math.max(box.height - 115, 115));
    setHover({ r, x, y, flip: x > box.width * 0.62 });
  };
  const ages = rows.map((r) => r.age);
  const lo = Math.min(...ages) - 0.5, hi = Math.max(...ages) + 0.5;
  const W = 900, H = 320, L = 36, B = 26;
  const x = (r: TalentRow) => L + ((r.age + jitter(r.id) * 0.7 - lo) / (hi - lo)) * (W - L - 10);
  const y = (v: number) => 8 + (1 - v / 100) * (H - B - 8);
  const ticks = [];
  for (let a = Math.ceil(lo); a <= hi; a++) ticks.push(a);
  const cls = (r: TalentRow) => (r.flags.includes("rising") && r.flags.includes("top_for_age") ? "both"
    : r.flags.includes("top_for_age") ? "top" : r.flags.includes("rising") ? "rising" : "plain");
  return (
    <div className="tm-wrap" onMouseLeave={() => setHover(null)}>
      <div className="chart-wrap">
      <svg className="talent-map" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Talent map: rating against age">
        {[50, 75, 90].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - 10} y1={y(v)} y2={y(v)} className="tm-level" />
            <text x={L + 4} y={y(v) - 3} className="tc-label">{v === 50 ? "world #32" : v === 75 ? "world #8" : "world #3"}</text>
          </g>
        ))}
        {[0, 25, 50, 75, 100].map((v) => <text key={v} x={L - 6} y={y(v) + 4} textAnchor="end" className="tc-label">{v}</text>)}
        {ticks.map((a) => <text key={a} x={L + ((a - lo) / (hi - lo)) * (W - L - 10)} y={H - 6} textAnchor="middle" className="tc-label">{a}</text>)}
        {[...rows].sort((a, b) => a.flags.length - b.flags.length).map((r) => (
          <circle key={`${r.id}:${r.category}`} cx={x(r)} cy={y(r.rating)} r={r.flags.length ? 5 : 3.2}
            className={`tm-dot ${cls(r)}${r.vbf ? " squad" : ""}`} onClick={() => navigate(`/archer/${r.id}?cat=${r.category}`)}
            onMouseEnter={(e) => pointAt(e, r)} onMouseMove={(e) => pointAt(e, r)}
            aria-label={`${r.name}, ${r.age}, rating ${fmtScore(r.rating)}`} />
        ))}
        {hover && (
          <circle cx={x(hover.r)} cy={y(hover.r.rating)} r={10} className="tm-focus" pointerEvents="none" />
        )}
      </svg>
      </div>
      {hover && <HoverCard {...hover} />}
    </div>
  );
}

export function Talent() {
  const { data, error, loading } = useDoc<TalentDoc>("page", "talent");
  const [params, setParams] = useSearchParams();
  const [shown, setShown] = useState(PAGE);
  const event = EVENTS.find(([k]) => k === params.get("event"))?.[0] ?? "all";
  const age = AGES.find(([k]) => k === params.get("age"))?.[0] ?? "all";
  const sort = SORTS.find(([k]) => k === params.get("sort"))?.[0] ?? "rating";
  const outside = params.get("outside") === "1";
  const flags = (params.get("flags") ?? "").split(",").filter((f): f is TalentFlag => f in FLAG_LABEL);
  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v === null || v === "all" || v === "") next.delete(k); else next.set(k, v);
    setParams(next, { replace: true });
    setShown(PAGE);
  };
  const rows = useMemo(() => (data ? data.rows.filter((r) =>
    (event === "all" || r.category === event) && (age === "all" || (age === "u18" ? r.age < 18 : r.age >= 18))
    && (!outside || !r.vbf) && flags.every((f) => r.flags.includes(f))) : []), [data, event, age, outside, flags.join()]);

  if (loading) return <div className="loading">Loading Talent ID…</div>;
  if (error || !data) return <div className="problem">Talent ID couldn't be loaded. Try again in a minute.</div>;
  const t = data.thresholds;
  const ordered = talentOrder(rows, sort);
  const toggle = (f: TalentFlag) => set("flags", (flags.includes(f) ? flags.filter((x) => x !== f) : [...flags, f]).join(","));

  return (
    <>
      <section className="board-head">
        <h1>Talent ID</h1>
        <p>
          Every rated archer under {data.max_age + 1}: how good they are for their age and how fast they are rising. The rating is
          already age-adjusted: juniors are scored against the world U21 and U18 benchmarks.<Info id="talent" />
        </p>
      </section>
      <div className="tabs" role="group" aria-label="Event">
        {EVENTS.map(([k, label]) => <button key={k} type="button" className="pill" aria-pressed={event === k} onClick={() => set("event", k)}>{label}</button>)}
      </div>
      <div className="filters">
        <div className="switch" role="group" aria-label="Age">
          {AGES.map(([k, label]) => <button key={k} type="button" className="pill" aria-pressed={age === k} onClick={() => set("age", k)}>{label}</button>)}
        </div>
        <div className="switch" role="group" aria-label="Flags">
          {(Object.keys(FLAG_LABEL) as TalentFlag[]).map((f) => (
            <button key={f} type="button" className={`pill flag-${f}`} aria-pressed={flags.includes(f)} onClick={() => toggle(f)}>{FLAG_LABEL[f]}</button>
          ))}
        </div>
        <button type="button" className="pill" aria-pressed={outside} onClick={() => set("outside", outside ? null : "1")}>Outside the squad only</button>
      </div>
      <section className="row1">
        <div className="card">
          <h3>Talent map<Info id="talent" /></h3>
          <p className="sub">Rating against age · {rows.length} archer-events · click a dot to open the archer</p>
          <TalentMap rows={rows} />
          <p className="sub band-key">
            <span><i className="sw tm both" />top for age and rising</span><span><i className="sw tm top" />top for age</span>
            <span><i className="sw tm rising" />rising</span><span><i className="sw tm plain" />others</span>
            <span><i className="sw tm squad" />VBF squad</span>
          </p>
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3>The list</h3>
          <div className="switch" role="group" aria-label="Order by">
            {SORTS.map(([k, label]) => <button key={k} type="button" className="pill" aria-pressed={sort === k} onClick={() => set("sort", k === "rating" ? null : k)}>{label}</button>)}
          </div>
          <p className="sub">
            World level: rating {t.world}+ · Top for age: best score of the last 12 months in the top {t.top_share}% of
            archers the same age in the event ({t.min_peers}+ of them) · Rising: {t.rising}+ points a year
          </p>
          {ordered.length === 0 ? <p className="empty">No archer matches these filters.</p> : (
            <div className="table-wrap">
              <table aria-label="Talent list">
                <thead><tr><th>Archer</th><th className="n">Age</th><th>Event</th><th className="n">Rating</th>
                  <th className="n">Best · 12 mo</th><th className="n">For their age</th><th className="n">Trend</th><th className="n">Form</th><th>Flags</th></tr></thead>
                <tbody>
                  {ordered.slice(0, shown).map((r) => (
                    <tr key={`${r.id}:${r.category}`}>
                      <td><Link to={`/archer/${r.id}?cat=${r.category}`}>{r.name}</Link>{r.vbf && <VbfMark size={14} />}<div className="dt">{r.state ?? ""}</div></td>
                      <td className="n">{r.age}</td>
                      <td className="muted">{r.label}</td>
                      <td className="n"><b>{fmtScore(r.rating)}</b>{r.provisional && <div className="dt">provisional</div>}</td>
                      <td className="n">{fmtScore(r.best)}</td>
                      <td className="n">{r.age_rank !== null ? <>{ordinal(r.age_rank)}<div className="dt">of {r.peers} aged {r.age}</div></> : DASH}</td>
                      <td className="n">{r.trend !== null ? <span className={r.trend > 0 ? "up" : r.trend < 0 ? "down" : ""}>{fmtGap(r.trend)}/yr</span> : DASH}</td>
                      <td className="n">{r.rise !== null ? <span className={r.rise > 0 ? "up" : r.rise < 0 ? "down" : ""}>{r.rise > 0 ? "▲" : r.rise < 0 ? "▼" : "▬"} {fmtGap(r.rise)}</span> : DASH}</td>
                      <td>{r.flags.map((f) => <span key={f} className={`tflag ${f}`}>{FLAG_LABEL[f]}</span>)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {ordered.length > shown && (
            <button type="button" className="pill more" onClick={() => setShown(shown + PAGE)}>Show {Math.min(PAGE, ordered.length - shown)} more of {ordered.length - shown}</button>
          )}
          {(data.suspect_dob?.length ?? 0) > 0 && (
            <p className="sub suspect">
              Left off: {data.suspect_dob!.length} archers whose roster date of birth makes them younger than {data.min_age}, which
              can't be right at these distances. Check their dates of birth:{" "}
              {data.suspect_dob!.map((s, i) => (
                <span key={s.id}>{i > 0 && ", "}<Link to={`/archer/${s.id}`}>{s.name}</Link> ({s.dob ?? "no date"})</span>
              ))}.
            </p>
          )}
        </div>
      </section>
    </>
  );
}
