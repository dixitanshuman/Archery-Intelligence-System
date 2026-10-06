import { Link, useParams } from "react-router";
import { DayChip } from "../components/DayChip";
import { Info } from "../components/Info";
import { VbfMark } from "../components/VbfMark";
import { useDoc } from "../lib/api";
import { DASH, fmtDate, fmtGap, fmtScore, ordinal } from "../lib/format";
import type { CompetitionDoc, CompetitionEvent, CompetitionRow } from "../types";
import { NotFound } from "./NotFound";

function Finish({ r }: { r: Pick<CompetitionRow, "finish" | "medal"> }) {
  if (r.medal) return <span className={`md ${r.medal.toLowerCase()}`}>{r.medal}</span>;
  return r.finish ? <>{ordinal(r.finish)}</> : <>{DASH}</>;
}

function Usual({ v }: { v: number | null }) {
  if (v === null) return <span className="muted">{DASH}</span>;
  return <span className={v > 0 ? "up" : v < 0 ? "down" : ""}>{fmtGap(v)}</span>;
}

function Event({ ev, cat }: { ev: CompetitionEvent; cat: string }) {
  return (
    <details className="cevent">
      <summary>
        <span className="ce-label">{ev.label}</span>
        <span className="ce-meta">{ev.field} archers{ev.leader !== null ? ` · top ${fmtScore(ev.leader)}` : ""}</span>
        <DayChip band={ev.band} index={ev.index} />
        <span className="ce-podium">
          {ev.podium.map((p) => <span key={p.medal + p.id} className={`md ${p.medal.toLowerCase()}`}>{p.name}</span>)}
        </span>
      </summary>
      <div className="table-wrap">
        <table aria-label={ev.label}>
          <thead><tr><th className="n">Q</th><th>Archer</th><th className="n">Score</th>
            <th className="n" title="This score against the archer's own usual level">vs own level</th><th>Finish</th></tr></thead>
          <tbody>
            {ev.rows.map((r) => (
              <tr key={r.id} className={r.vbf ? "squad-row" : undefined}>
                <td className="n">{r.rank ?? DASH}</td>
                <td><Link to={`/archer/${r.id}?cat=${cat}`}>{r.name}</Link>{r.vbf && <VbfMark size={14} />}<div className="dt">{r.state ?? ""}</div></td>
                <td className="n">{fmtScore(r.score)}{r.rounds > 1 && <span className="calc">avg of {r.rounds}</span>}</td>
                <td className="n"><Usual v={r.vs_usual} /></td>
                <td><Finish r={r} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sub">{ev.index !== null
        ? `Measured on ${ev.measured} archers with a usual level; the field's median was ${fmtGap(ev.index)} points against it.`
        : "Not measured: fewer than 8 archers here have a usual level to compare with."}</p>
    </details>
  );
}

export function Competition() {
  const { id } = useParams();
  const { data, error, loading } = useDoc<CompetitionDoc>("competition", id);
  if (loading) return <div className="loading">Loading the competition…</div>;
  if (error === "not_found") return <NotFound />;
  if (error || !data) return <div className="problem">The competition couldn't be loaded. Try again in a minute.</div>;
  const w = data.weather;
  const dates = data.date_to && data.date_to !== data.day ? `${fmtDate(data.day)} – ${fmtDate(data.date_to)}` : fmtDate(data.day);
  const medals = data.squad_medals.gold + data.squad_medals.silver + data.squad_medals.bronze;
  return (
    <>
      <section className="board-head">
        <p className="crumb"><Link to="/competitions">Competitions</Link></p>
        <h1>{data.name}</h1>
        <p>{[data.type, dates, data.venue].filter(Boolean).join(" · ")}</p>
      </section>
      <section className="row2 even">
        <div className="card">
          <h3>The day<Info id="tough-day" /></h3>
          {data.index !== null && data.band ? (
            <>
              <div className="day-big"><DayChip band={data.band} index={data.index} /></div>
              <p className="sub">
                Archer for archer, the field shot a median {fmtGap(data.index)} points against its own usual level, across the
                {" "}{data.events.filter((e) => e.index !== null).length} events that could be measured.
              </p>
              <div className="day-events">
                {data.events.filter((e) => e.index !== null).map((e) => (
                  <div key={e.event_id}><span>{e.label}</span><DayChip band={e.band} index={e.index} /></div>
                ))}
              </div>
            </>
          ) : <p className="empty">Not measured: too few archers with a usual level to compare.</p>}
        </div>
        <div className="card">
          <h3>Weather while shooting</h3>
          {w ? (
            <>
              <div className="wx">
                <div><strong>{w.wind !== null ? Math.round(w.wind) : DASH}<small> km/h</small></strong><span>wind · {w.wind_band}</span></div>
                <div><strong>{w.gust !== null ? Math.round(w.gust) : DASH}<small> km/h</small></strong><span>strongest gust</span></div>
                <div><strong>{w.temperature !== null ? Math.round(w.temperature) : DASH}<small>°C</small></strong><span>temperature</span></div>
                <div><strong>{w.rain ? w.rain : 0}<small> mm</small></strong><span>rain</span></div>
              </div>
              {w.days.length > 1 && (
                <table className="mini">
                  <thead><tr><th>Day</th><th className="n">Wind</th><th className="n">Gust</th><th>From</th><th className="n">°C</th><th className="n">Rain</th></tr></thead>
                  <tbody>
                    {w.days.map((d) => (
                      <tr key={d.day}><td>{fmtDate(d.day)}</td><td className="n">{d.wind !== null ? Math.round(d.wind) : DASH}</td>
                        <td className="n">{d.gust !== null ? Math.round(d.gust) : DASH}</td><td>{d.direction}</td>
                        <td className="n">{d.temperature !== null ? Math.round(d.temperature) : DASH}</td><td className="n">{d.rain ?? DASH}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="sub">{w.place}, averaged over 08:00–17:00 · Open-Meteo. Weather is context for the day, not proof of its cause.</p>
            </>
          ) : <p className="empty">No weather: the venue couldn't be placed, or the record was unavailable.</p>}
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3 className="with-mark"><VbfMark size={22} decorative />The squad here</h3>
          <p className="sub">{data.squad.length === 0 ? "No squad member shot this competition."
            : `${new Set(data.squad.map((s) => s.id)).size} members${medals ? ` · ${medals} medal${medals === 1 ? "" : "s"}` : ""} · "vs own level" is each score against that archer's usual`}</p>
          {data.squad.length > 0 && (
            <div className="table-wrap">
              <table aria-label="The squad here">
                <thead><tr><th>Archer</th><th>Event</th><th className="n">Score</th><th className="n">vs own level</th><th className="n">Field</th><th>Q → Finish</th></tr></thead>
                <tbody>
                  {data.squad.map((s) => (
                    <tr key={`${s.id}:${s.event}`}>
                      <td><Link to={`/archer/${s.id}?cat=${s.category}`}>{s.name}</Link></td>
                      <td className="muted">{s.event}</td>
                      <td className="n">{fmtScore(s.score)}</td>
                      <td className="n"><Usual v={s.vs_usual} /></td>
                      <td className="n muted">{s.event_index !== null ? fmtGap(s.event_index) : DASH}</td>
                      <td>{s.rank ? `Q${s.rank}` : DASH} → <Finish r={s} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3>Events</h3>
          <p className="sub">Open an event for its full qualification list · squad archers highlighted</p>
          {data.events.map((ev) => <Event key={ev.event_id} ev={ev} cat={ev.category} />)}
        </div>
      </section>
    </>
  );
}
