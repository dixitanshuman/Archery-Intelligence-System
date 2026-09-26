import { Link } from "react-router";
import { DASH, fmtGap, fmtScore } from "../lib/format";
import type { SquadEvent } from "../types";
import { Info } from "./Info";

const MARKS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];
const BANDS = [
  ["world3", "World #3 level · 90+"], ["world8", "World #8 · 75–90"], ["world32", "World #32 · 50–75"], ["below", "Below world #32"],
] as const;

function Board({ event }: { event: SquadEvent }) {
  const rated = event.rows.filter((r) => r.rating !== null).length;
  return (
    <section className="evboard" aria-labelledby={`ev-${event.key}`}>
      <header>
        <h4 id={`ev-${event.key}`}><Link to={`/leaderboards?cat=${event.key}`}>{event.label}</Link></h4>
        <span>{event.rows.length === 0 ? "no squad archer" : `${rated} rated${event.rows.length > rated ? ` · ${event.rows.length - rated} unrated` : ""}`}</span>
      </header>
      {event.rows.length === 0 ? <p className="empty">No squad member has shot this event.</p> : (
        <>
          <div className="ev-scale" aria-hidden="true">
            <span />
            <span className="ev-ticks">{MARKS.map((m) => <em key={m.at} style={{ left: `${m.at}%` }}>{m.label}</em>)}</span>
          </div>
          <ol className="ev-rows">
            {event.rows.map((r, i) => (
              <li key={r.id} className={`ev-row ${r.band}`}>
                <span className={`ev-pos p${i + 1}`}>{r.rating === null ? DASH : i + 1}</span>
                <span className="ev-who">
                  <Link to={`/archer/${r.id}?cat=${event.key}`}>{r.name}</Link>
                  <small>{r.rank !== null ? `national #${r.rank}` : r.rating === null ? "no rating yet" : "not ranked"}{r.provisional ? " · provisional" : ""}</small>
                </span>
                <span className="ev-bar" role="img" aria-label={r.rating === null ? "unrated" : `rating ${fmtScore(r.rating)}`}>
                  {r.rating !== null && <i style={{ width: `${Math.min(r.rating, 100)}%` }} />}
                  {MARKS.map((m) => <b key={m.at} style={{ left: `${m.at}%` }} />)}
                </span>
                <strong className="ev-val">{fmtScore(r.rating)}</strong>
                <span className={`ev-form ${r.rise === null ? "" : r.rise > 0 ? "up" : r.rise < 0 ? "down" : "flat"}`}
                  title="Form points against their own two-year Average points">
                  {r.rise === null ? "" : `${r.rise > 0 ? "▲" : r.rise < 0 ? "▼" : "▬"} ${fmtGap(r.rise)}`}
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}

/** The squad by event: who leads and who trails in each, against the world levels. */
export function EventBoards({ events }: { events: SquadEvent[] }) {
  return (
    <>
      <p className="sub ev-key">
        {BANDS.map(([k, label]) => <span key={k}><i className={`sw ${k}`} />{label}</span>)}
        <span><b className="up">▲</b>/<b className="down">▼</b> form above or below their own level<Info id="squad" /></span>
      </p>
      <div className="evboards">{events.map((e) => <Board key={e.key} event={e} />)}</div>
    </>
  );
}
