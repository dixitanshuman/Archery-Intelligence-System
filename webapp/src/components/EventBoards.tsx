import { Link } from "react-router";
import { fmtGap, fmtScore } from "../lib/format";
import type { SquadEvent } from "../types";

/** A board's rows may come from several events (the level boards): each then carries its own event. */
type BoardRow = SquadEvent["rows"][number] & { category?: string; event?: string };
export interface BoardData { key: string; label: string; rows: BoardRow[]; link?: string }
import { Info } from "./Info";

const MARKS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];
const BANDS = [
  ["world3", "World #3 level · 90+"], ["world8", "World #8 · 75–90"], ["world32", "World #32 · 50–75"], ["below", "Below world #32"],
] as const;

function Board({ event }: { event: BoardData }) {
  return (
    <section className="evboard" aria-labelledby={`ev-${event.key}`}>
      <header>
        <h4 id={`ev-${event.key}`}>{event.link ? <Link to={event.link}>{event.label}</Link> : event.label}</h4>
        <span>{event.rows.length === 0 ? "no squad archer rated" : `${event.rows.filter((r) => r.rating !== null).length} rated`}</span>
      </header>
      {event.rows.length === 0 ? <p className="empty">No squad member is rated here yet.</p> : (
        <>
          <div className="ev-scale" aria-hidden="true">
            <span />
            <span className="ev-ticks">{MARKS.map((m) => <em key={m.at} style={{ left: `${m.at}%` }}>{m.label}</em>)}</span>
          </div>
          <ol className="ev-rows">
            {event.rows.map((r, i) => (
              <li key={`${r.id}:${r.category ?? event.key}`} className={`ev-row ${r.band}`}>
                <span className={`ev-pos p${i + 1}`}>{i + 1}</span>
                <span className="ev-who">
                  <Link to={`/archer/${r.id}?cat=${r.category ?? event.key}`}>{r.name}</Link>
                  <small>{r.event ? `${r.event} · ` : ""}{r.rank !== null ? `national #${r.rank}` : "not ranked"}{r.provisional ? " · provisional" : ""}</small>
                </span>
                <span className="ev-bar" role="img" aria-label={r.rating === null ? "unrated" : `rating ${fmtScore(r.rating)}`}>
                  {r.rating !== null && <i style={{ width: `${Math.min(r.rating, 100)}%` }} />}
                  {MARKS.map((m) => <b key={m.at} style={{ left: `${m.at}%` }} />)}
                </span>
                <strong className="ev-val">{fmtScore(r.rating)}</strong>
                <span className={`ev-form ${r.rise === null ? "" : r.rise > 0 ? "up" : r.rise < 0 ? "down" : "flat"}`}
                  title="Form points against their own two-year Consistency points">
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

/** The squad by event (or by level): who leads and who trails in each, against the world levels. */
export function EventBoards({ events, groups }: { events?: BoardData[]; groups?: { level: string; boards: BoardData[] }[] }) {
  return (
    <>
      <p className="sub ev-key">
        {BANDS.map(([k, label]) => <span key={k}><i className={`sw ${k}`} />{label}</span>)}
        <span><b className="up">▲</b>/<b className="down">▼</b> form above or below their own level<Info id="squad" /></span>
      </p>
      {events && <div className="evboards">{events.map((e) => <Board key={e.key} event={e} />)}</div>}
      {groups?.map((g) => (
        <div key={g.level} className="evgroup">
          <h4 className="evgroup-h">{g.level}<span>{((n) => `${n} archer${n === 1 ? "" : "s"}`)(new Set(g.boards.flatMap((b) => b.rows.map((r) => r.id))).size)}</span></h4>
          {g.boards.length === 0 ? <p className="empty">No {g.level} squad archer is rated here yet.</p>
            : <div className="evboards">{g.boards.map((b) => <Board key={b.key} event={b} />)}</div>}
        </div>
      ))}
    </>
  );
}
