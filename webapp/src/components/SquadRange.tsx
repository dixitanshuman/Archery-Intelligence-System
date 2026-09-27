import { fmtScore, worldLevel } from "../lib/format";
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

/** The squad laid out on an archery range: a lane per event, its team of three on the line, reserves on the bench. */
export function SquadRange({ lineup }: { lineup: Lineup }) {
  return (
    <div className="range">
      <div className="rg-hud">
        <div className="rg-panel">
          <div className="rg-k"><VbfMark size={22} decorative /> VBF squad</div>
          <div className="rg-line"><span>Members</span><b>{lineup.members}</b></div>
          <div className="rg-line"><span>On the line</span><b>{lineup.on_line}</b></div>
          <div className="rg-line"><span>Team size</span><b>{lineup.team_size}</b></div>
        </div>
        <div className="rg-panel rg-overall">
          <div className="rg-k">Overall squad<Info id="squad-range" /></div>
          <strong>{fmtScore(lineup.overall)}</strong>
          <span>{lineup.overall !== null ? worldLevel(lineup.overall) : "no rated archer yet"}</span>
        </div>
      </div>
      <div className="rg-field-wrap">
        <div className="rg-field" style={{ gridTemplateColumns: `repeat(${lineup.lanes.length}, minmax(214px, 1fr))` }}>
          {lineup.lanes.map((lane) => (
            <section key={lane.key} className="rg-lane" aria-label={`${lane.label}: team of ${lane.team.length}`}>
              <div className="rg-end"><Butt /><span className="rg-dist">{lane.distance} m</span></div>
              <div className="rg-team">
                {lane.team.map((c, i) => (
                  <div key={c.id} className={`rg-slot s${i}`}><MiniCard c={c} role={i === 0 ? "Lead" : undefined} /></div>
                ))}
                {Array.from({ length: lane.open }, (_, i) => (
                  <div key={`open${i}`} className={`rg-slot s${lane.team.length + i}`}><span className="rg-open">Open spot</span></div>
                ))}
              </div>
              <div className="rg-foot">
                <span className="rg-event">{lane.label}</span>
                <span className="rg-team-rating">{lane.team_rating !== null ? <>Team <b>{fmtScore(lane.team_rating)}</b></> : "No team yet"}</span>
                {lane.depth > lane.team.length && <span className="rg-depth">+{lane.depth - lane.team.length} more rated</span>}
              </div>
            </section>
          ))}
        </div>
        <div className="rg-shooting-line" aria-hidden="true"><span>Shooting line</span></div>
      </div>
      {lineup.reserves.length > 0 && (
        <div className="rg-bench">
          <div className="rg-bench-k">Reserves</div>
          <div className="rg-bench-row">
            {lineup.reserves.map((c) => <div key={c.id} className="rg-slot"><MiniCard c={c} /></div>)}
          </div>
        </div>
      )}
      {lineup.unrated.length > 0 && <p className="sub rg-unrated">Not rated yet: {lineup.unrated.join(", ")}.</p>}
    </div>
  );
}
