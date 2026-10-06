import { Link, useNavigate } from "react-router";
import { DASH, fmtDate, fmtGap, fmtScore } from "../lib/format";
import type { CompetitionIndex, VenueRow } from "../types";
import { BAND_CLASS, DayChip } from "./DayChip";
import { Info } from "./Info";

/** Each venue's typical day, toughest at the top: a bar either side of zero. */
function VenueBars({ venues }: { venues: VenueRow[] }) {
  const rows = venues.filter((v) => v.index !== null);
  const top = Math.max(4, ...rows.map((v) => Math.abs(v.index ?? 0)));
  const W = 900, L = 260, row = 26, H = rows.length * row + 26, mid = L + (W - L - 20) / 2, half = (W - L - 20) / 2;
  return (
    <div className="chart-wrap">
      <svg className="venue-bars" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="How tough each venue plays, toughest first">
        <line x1={mid} x2={mid} y1={0} y2={H - 20} className="tc-zero" />
        <text x={mid - 6} y={H - 4} textAnchor="end" className="tc-label">← tougher than usual</text>
        <text x={mid + 6} y={H - 4} className="tc-label">kinder than usual →</text>
        {rows.map((v, i) => {
          const w = ((v.index ?? 0) / top) * (half - 50);
          const y = i * row + 4;
          return (
            <g key={v.place}>
              <text x={L - 10} y={y + 15} textAnchor="end" className="vb-name">{v.place}</text>
              <rect x={w >= 0 ? mid : mid + w} y={y + 3} width={Math.max(2, Math.abs(w))} height={row - 8} rx={3}
                className={`tc-bar ${v.band ? BAND_CLASS[v.band] : "typical"}`}>
                <title>{`${v.place}: typical day ${fmtGap(v.index)} over ${v.measured} competition${v.measured === 1 ? "" : "s"}`}</title>
              </rect>
              <text x={w >= 0 ? mid + w + 6 : mid + w - 6} y={y + 15} textAnchor={w >= 0 ? "start" : "end"} className="vb-val">
                {fmtGap(v.index)} <tspan className="vb-n">· {v.competitions}</tspan>
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/** Every competition by its mean wind and how tough its day was, with the fitted line. */
function WindScatter({ index }: { index: CompetitionIndex }) {
  const navigate = useNavigate();
  const pts = index.wind_points ?? [];
  const fit = index.wind_fit;
  if (pts.length === 0) return <p className="empty">No competition has both weather and a measured day.</p>;
  const W = 900, H = 300, L = 44, B = 32, T = 10, R = 16;
  const xMax = Math.ceil(Math.max(...pts.map((p) => p.wind)) / 2) * 2 + 1;
  const yTop = Math.max(4, ...pts.map((p) => Math.abs(p.index)));
  const sx = (w: number) => L + (w / xMax) * (W - L - R);
  const sy = (v: number) => T + (1 - (v + yTop) / (2 * yTop)) * (H - T - B);
  const ticks: number[] = [];
  for (let w = 0; w <= xMax; w += 2) ticks.push(w);
  return (
    <div className="chart-wrap">
      <svg className="wind-scatter" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Mean wind against how tough the day was">
        <line x1={L} x2={W - R} y1={sy(0)} y2={sy(0)} className="tc-zero" />
        {ticks.map((w) => <text key={w} x={sx(w)} y={H - 12} textAnchor="middle" className="tc-label">{w}</text>)}
        <text x={W - R} y={H - 12} textAnchor="end" className="tc-label">mean wind, km/h</text>
        <text x={L - 6} y={sy(yTop) + 10} textAnchor="end" className="tc-label">kind</text>
        <text x={L - 6} y={sy(-yTop)} textAnchor="end" className="tc-label">tough</text>
        {fit && (
          <line className="fit-line" x1={sx(fit.wind_min)} x2={sx(fit.wind_max)}
            y1={sy(fit.intercept + fit.slope * fit.wind_min)} y2={sy(fit.intercept + fit.slope * fit.wind_max)} />
        )}
        {pts.map((p) => (
          <circle key={p.id} cx={sx(p.wind)} cy={sy(p.index)} r={6} className={`tc-bar ws-dot ${p.band ? BAND_CLASS[p.band] : "typical"}`}
            onClick={() => navigate(`/competitions/${p.id}`)}>
            <title>{`${p.name} · ${fmtDate(p.day)} · wind ${fmtScore(p.wind)} km/h · day ${fmtGap(p.index)}`}</title>
          </circle>
        ))}
      </svg>
    </div>
  );
}

export function Venues({ index }: { index: CompetitionIndex }) {
  const venues = index.venues ?? [];
  const fit = index.wind_fit;
  return (
    <>
      <section className="row1">
        <div className="card">
          <h3>How each venue plays<Info id="venues" /></h3>
          <p className="sub">The median of its competitions' days: the field against its own usual level · toughest first · the number is how many competitions</p>
          <VenueBars venues={venues} />
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3>Wind and the day<Info id="venues" /></h3>
          <p className="sub">
            Each dot a competition: its mean wind over shooting hours against how tough its day was · click one to open it
            {fit ? <> · <b>r = {fit.r.toFixed(2)}</b>: each extra km/h of mean wind goes with about <b>{fmtGap(fit.slope)}</b> points on the day</> : ""}
          </p>
          <WindScatter index={index} />
        </div>
      </section>
      <section className="row1">
        <div className="card">
          <h3>Every venue</h3>
          <p className="sub">Venues named as the weather lookup places them, so one ground's several spellings count once</p>
          <div className="table-wrap">
            <table aria-label="Venues">
              <thead><tr><th>Venue</th><th>Typical day</th><th className="n">Range</th><th className="n">Wind</th><th className="n">Temp.</th><th className="n">Rain</th><th>Squad</th></tr></thead>
              <tbody>
                {venues.map((v) => (
                  <tr key={v.place}>
                    <td>
                      <b>{v.place}</b>
                      <div className="dt">{v.competitions} competition{v.competitions === 1 ? "" : "s"} · {fmtDate(v.first)}{v.first !== v.last ? ` – ${fmtDate(v.last)}` : ""}</div>
                      <details className="venue-list">
                        <summary>Competitions</summary>
                        <ul>{v.list.map((c) => <li key={c.id}><Link to={`/competitions/${c.id}`}>{c.name}</Link> <span className="dt">{fmtDate(c.day)}</span> <DayChip band={c.band} index={c.index} /></li>)}</ul>
                      </details>
                    </td>
                    <td>{v.band ? <DayChip band={v.band} index={v.index} /> : <span className="muted">not measured</span>}</td>
                    <td className="n">{v.toughest !== null && v.kindest !== null && v.measured > 1 ? `${fmtGap(v.toughest)} … ${fmtGap(v.kindest)}` : DASH}</td>
                    <td className="n">{v.wind !== null ? <>{fmtScore(v.wind)} km/h{v.gust !== null && <div className="dt">gusts to {Math.round(v.gust)}</div>}</> : DASH}</td>
                    <td className="n">{v.temperature !== null ? `${fmtScore(v.temperature)}°C` : DASH}</td>
                    <td className="n">{v.rain !== null ? `${fmtScore(v.rain)} mm` : DASH}</td>
                    <td>
                      {(v.squad_medals.gold || v.squad_medals.silver || v.squad_medals.bronze) ? (
                        <div className="mtally" title={`Squad medals here: ${v.squad_medals.gold} gold, ${v.squad_medals.silver} silver, ${v.squad_medals.bronze} bronze`}>
                          {v.squad_medals.gold > 0 && <span><i className="g" />{v.squad_medals.gold}</span>}
                          {v.squad_medals.silver > 0 && <span><i className="s" />{v.squad_medals.silver}</span>}
                          {v.squad_medals.bronze > 0 && <span><i className="b" />{v.squad_medals.bronze}</span>}
                        </div>
                      ) : <span className="muted">{DASH}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </>
  );
}
