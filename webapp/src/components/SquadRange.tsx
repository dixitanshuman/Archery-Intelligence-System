import { useState } from "react";
import { fmtScore, worldLevel } from "../lib/format";
import { levelLanes } from "../lib/squadFilter";
import type { Lineup } from "../types";
import { Info } from "./Info";
import { MiniCard } from "./PlayerCard";
import { VbfMark } from "./VbfMark";

/** A target butt on its stand, seen down the range. */
function Butt() {
  return (
    <svg className="rg-butt" viewBox="0 0 60 70" aria-hidden="true" focusable="false">
      <path d="M12 44 L6 70 M48 44 L54 70 M30 46 L30 70" stroke="#6D4C2F" strokeWidth="3" strokeLinecap="round" />
      <rect x="4" y="2" width="52" height="46" rx="4" fill="#E9DFC8" stroke="#B9A57C" strokeWidth="1.5" />
      {["#F4F1E8", "#1F2330", "#1E88E5", "#E53935", "#F5C518"].map((fill, i) => (
        <circle key={fill} cx="30" cy="25" r={19 - i * 3.8} fill={fill} stroke={i === 1 ? "#F4F1E8" : "none"} strokeWidth=".6" />
      ))}
      <circle cx="30" cy="25" r="1" fill="#1F2330" />
    </svg>
  );
}

/** A level's bench: its members not on the line, at their main event. */
function Bench({ title, cards }: { title: string; cards: Lineup["mains"] }) {
  if (cards.length === 0) return null;
  return (
    <div className="rg-bench">
      <div className="rg-bench-k">{title}</div>
      <div className="rg-bench-row">
        {cards.map((c) => <div key={c.id} className="rg-slot"><MiniCard c={c} /></div>)}
      </div>
    </div>
  );
}

/** The squad laid out on an archery range: a lane per event, its team on the line, reserves on the bench.
 *  The team size is the viewer's choice; every figure for every size comes published. */
export function SquadRange({ lineup: published, levels, only }: { lineup: Lineup; levels: Map<string, string | null>; only: string | null }) {
  const [size, setSize] = useState(published.team_size);
  const lineup = levelLanes(published, levels, only);
  const rows = [...new Set(lineup.lanes.map((l) => l.level ?? ""))].map((level) => ({ level, lanes: lineup.lanes.filter((l) => (l.level ?? "") === level) }));
  const k = size - 1;
  const onLine = new Set(lineup.lanes.flatMap((l) => l.ranked.slice(0, size).map((c) => c.id)));
  const reserves = lineup.mains.filter((c) => !onLine.has(c.id));
  const overall = lineup.overall[k];
  return (
    <div className="range">
      <div className="rg-hud">
        <div className="rg-panel">
          <div className="rg-k"><VbfMark size={22} decorative /> VBF squad</div>
          <div className="rg-line"><span>Members</span><b>{lineup.members}</b></div>
          <div className="rg-line"><span>On the line</span><b>{lineup.on_line[k]}</b></div>
          <label className="rg-size" htmlFor="rg-size">
            <span>Team size <b>{size}</b></span>
            <input id="rg-size" type="range" min={1} max={lineup.max_team} step={1} value={size}
              onChange={(e) => setSize(Number(e.target.value))} aria-valuetext={`${size} archers per team`} />
            <span className="rg-ticks" aria-hidden="true">
              {Array.from({ length: lineup.max_team }, (_, i) => <i key={i} className={i + 1 === lineup.team_size ? "std" : undefined}>{i + 1}</i>)}
            </span>
          </label>
        </div>
        <div className="rg-panel rg-overall">
          <div className="rg-k">Overall squad<Info id="squad-range" /></div>
          <strong>{fmtScore(overall)}</strong>
          <span>{overall !== null ? worldLevel(overall) : "no rated archer yet"}</span>
        </div>
      </div>
      {rows.map((row) => (
      <div key={row.level} className="rg-level">
        <h4 className="rg-level-h">{row.level}</h4>
      <div className="rg-field-wrap">
        <div className="rg-field" style={{ gridTemplateColumns: `repeat(${row.lanes.length}, minmax(214px, 1fr))`, minWidth: row.lanes.length * 222 }}>
          {row.lanes.map((lane) => {
            const team = lane.ranked.slice(0, size);
            const open = size - team.length;
            const rating = lane.team_ratings[k];
            return (
              <section key={lane.key} className="rg-lane" aria-label={`${lane.label}: team of ${team.length}`}>
                <div className="rg-end"><Butt /><span className="rg-dist">{lane.tag ?? `${lane.distance} m`}</span></div>
                <div className="rg-team">
                  {team.map((c, i) => (
                    <div key={c.id} className={i === 0 ? "rg-slot lead" : "rg-slot"}><MiniCard c={c} role={i === 0 && size > 1 ? "Lead" : undefined} /></div>
                  ))}
                  {Array.from({ length: open }, (_, i) => (
                    <div key={`open${i}`} className={team.length + i === 0 ? "rg-slot lead" : "rg-slot"}><span className="rg-open">Open spot</span></div>
                  ))}
                </div>
                <div className="rg-foot">
                  <span className="rg-event">{lane.tag ?? lane.label}</span>
                  <span className="rg-team-rating">{rating !== null ? <>Team <b>{fmtScore(rating)}</b></> : "No team yet"}</span>
                  <span className="rg-depth">{lane.ranked.length > team.length ? `+${lane.ranked.length - team.length} more rated` : " "}</span>
                </div>
              </section>
            );
          })}
        </div>
        <div className="rg-shooting-line" aria-hidden="true" style={{ minWidth: row.lanes.length * 222 }}><span>Shooting line</span></div>
      </div>
      <Bench title={`${row.level} reserves`} cards={reserves.filter((c) => levels.get(c.id) === row.level)} />
      </div>
      ))}
      {/* Anyone whose level is not on record has no level row: their reserves come last, so nobody drops off. */}
      <Bench title="Reserves · level not on record"
        cards={reserves.filter((c) => !rows.some((r) => r.level === levels.get(c.id)))} />
      {lineup.unrated.length > 0 && <p className="sub rg-unrated">Not rated yet: {lineup.unrated.join(", ")}.</p>}
    </div>
  );
}
