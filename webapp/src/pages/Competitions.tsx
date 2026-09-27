import { Link, useNavigate, useSearchParams } from "react-router";
import { BAND_CLASS, DayChip } from "../components/DayChip";
import { Info } from "../components/Info";
import { Venues } from "../components/Venues";
import { useDoc } from "../lib/api";
import { DASH, fmtDate, fmtGap } from "../lib/format";
import type { CompetitionIndex } from "../types";

/** One bar per competition, oldest left: below the line the field shot under its usual level. */
function ToughChart({ comps }: { comps: CompetitionIndex["competitions"] }) {
  const navigate = useNavigate();
  const shown = [...comps].filter((c) => c.index !== null).reverse();
  if (shown.length === 0) return null;
  const top = Math.max(4, ...shown.map((c) => Math.abs(c.index ?? 0)));
  const W = 900, H = 220, mid = H / 2, step = W / shown.length, bar = Math.max(4, step * 0.64);
  const years = shown.map((c, i) => ({ i, y: c.day.slice(0, 4) })).filter((d, k, all) => k === 0 || all[k - 1].y !== d.y);
  return (
    <div className="chart-wrap">
      <svg className="tough-chart" viewBox={`0 0 ${W} ${H + 18}`} role="img" aria-label="How tough each national competition was, oldest first">
        {[-top, -top / 2, top / 2, top].map((v) => (
          <line key={v} x1={0} x2={W} y1={mid - (v / top) * (mid - 10)} y2={mid - (v / top) * (mid - 10)} className="tc-grid" />
        ))}
        <line x1={0} x2={W} y1={mid} y2={mid} className="tc-zero" />
        <text x={4} y={14} className="tc-label">kinder than usual</text>
        <text x={4} y={H - 4} className="tc-label">tougher than usual</text>
        {years.map((d) => (
          <g key={d.y}>
            <line x1={d.i * step} x2={d.i * step} y1={0} y2={H} className="tc-year" />
            <text x={d.i * step + 3} y={H + 14} className="tc-label">{d.y}</text>
          </g>
        ))}
        {shown.map((c, i) => {
          const h = ((c.index ?? 0) / top) * (mid - 10);
          return (
            <rect key={c.id} x={i * step + (step - bar) / 2} width={bar} y={h >= 0 ? mid - h : mid} height={Math.max(1.5, Math.abs(h))}
              rx={1.5} className={`tc-bar ${c.band ? BAND_CLASS[c.band] : "typical"}`} onClick={() => navigate(`/competitions/${c.id}`)}>
              <title>{`${c.name} · ${fmtDate(c.day)} · ${c.band ?? ""} ${fmtGap(c.index)}`}</title>
            </rect>
          );
        })}
      </svg>
    </div>
  );
}

export function Competitions() {
  const { data, error, loading } = useDoc<CompetitionIndex>("page", "competitions");
  const [params, setParams] = useSearchParams();
  const view = params.get("view") === "venues" ? "venues" : "all";
  if (loading) return <div className="loading">Loading the competitions…</div>;
  if (error || !data) return <div className="problem">The competitions couldn't be loaded. Try again in a minute.</div>;
  return (
    <>
      <section className="board-head">
        <h1>Competitions</h1>
        <p>
          Every national competition on record, and how hard its day was: the field, archer by archer, against its own usual
          level. A tough day is one where most archers shot below their norm, whoever was entered.<Info id="tough-day" />
        </p>
      </section>
      <div className="tabs" role="group" aria-label="View">
        <button type="button" className="pill" aria-pressed={view === "all"} onClick={() => setParams({}, { replace: true })}>Competitions</button>
        <button type="button" className="pill" aria-pressed={view === "venues"} onClick={() => setParams({ view: "venues" }, { replace: true })}>Venues</button>
      </div>
      {view === "venues" ? <Venues index={data} /> : (<>
      <section className="row1">
        <div className="card">
          <h3>How tough each competition was<Info id="tough-day" /></h3>
          <p className="sub">Points the field shot against its usual level, oldest first · click a bar to open the competition</p>
          <ToughChart comps={data.competitions} />
          <p className="sub band-key">
            {(["Very tough", "Tough", "Typical", "Kind", "Very kind"] as const).map((b) => (
              <span key={b}><i className={`sw ${BAND_CLASS[b]}`} />{b}</span>
            ))}
            <span>· Very tough is the toughest tenth of competitions, Tough the next 15%</span>
          </p>
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3>All national competitions</h3>
          <p className="sub">Newest first · wind is the mean over shooting hours, 08:00–17:00</p>
          <div className="table-wrap">
            <table aria-label="National competitions">
              <thead><tr><th>Competition</th><th>The day</th><th className="n">Wind</th><th className="n">Archers</th><th>Squad</th></tr></thead>
              <tbody>
                {data.competitions.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <Link to={`/competitions/${c.id}`}>{c.name}</Link>
                      <div className="dt">{fmtDate(c.day)}{c.type ? ` · ${c.type}` : ""}{c.venue ? ` · ${c.venue}` : ""}</div>
                    </td>
                    <td>{c.band ? <DayChip band={c.band} index={c.index} /> : <span className="muted">not measured</span>}</td>
                    <td className="n">{c.wind !== null ? <>{Math.round(c.wind)} km/h<div className="dt">{c.wind_band}</div></> : DASH}</td>
                    <td className="n">{c.archers}<div className="dt">{c.events} events</div></td>
                    <td>
                      {c.squad === 0 ? <span className="muted">{DASH}</span> : (
                        <>{c.squad} archer{c.squad === 1 ? "" : "s"}
                          {(c.squad_medals.gold || c.squad_medals.silver || c.squad_medals.bronze) ? (
                            <div className="mtally" title={`Squad medals: ${c.squad_medals.gold} gold, ${c.squad_medals.silver} silver, ${c.squad_medals.bronze} bronze`}>
                              {c.squad_medals.gold > 0 && <span><i className="g" />{c.squad_medals.gold}</span>}
                              {c.squad_medals.silver > 0 && <span><i className="s" />{c.squad_medals.silver}</span>}
                              {c.squad_medals.bronze > 0 && <span><i className="b" />{c.squad_medals.bronze}</span>}
                            </div>
                          ) : null}
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
      </>)}
    </>
  );
}
