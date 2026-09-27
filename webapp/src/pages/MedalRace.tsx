import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Info } from "../components/Info";
import { VbfMark } from "../components/VbfMark";
import { useDoc } from "../lib/api";
import { fmtDate } from "../lib/format";
import type { RaceDoc, RaceRow } from "../types";

const SCOPES = [["all", "All"], ["national", "National"], ["international", "International"]] as const;
const EVENTS = [
  ["all", "All events"], ["RM70", "Recurve Men 70 m"], ["RM60", "Recurve Men 60 m"], ["RW70", "Recurve Women 70 m"],
  ["RW60", "Recurve Women 60 m"], ["CM50", "Compound Men"], ["CW50", "Compound Women"],
] as const;
const SPEEDS = [1, 2, 4] as const;
/** One competition per step at 1×. */
const STEP_MS = 1100;
/** Arrows shown in the race; a frame carries two more so a climber slides in. */
const LANES = 10;

function Lane({ row, rank, max, name, vbf, won, strike }: {
  row: RaceRow; rank: number; max: number; name: string; vbf: boolean; won: boolean; strike: boolean;
}) {
  const pct = max > 0 ? (row.total / max) * 88 : 0;
  return (
    <div className={`lane${rank >= LANES ? " off" : ""}${won ? " won" : ""}${strike ? " strike" : ""}`}
      style={{ transform: `translateY(${rank * 100}%)` }} aria-hidden={rank >= LANES}>
      <div className="lane-name">
        <span className="lane-rank">{rank + 1}</span>
        <Link to={`/archer/${row.id}`} tabIndex={rank >= LANES ? -1 : undefined}>{name}</Link>
        {vbf && <VbfMark size={14} decorative />}
      </div>
      <div className="lane-track">
        <div className="arrow" style={{ width: strike ? undefined : `${Math.max(pct, 3)}%` }}>
          <span className="fletch" />
          <span className="shaft">
            {row.gold > 0 && <i className="g" style={{ flexGrow: row.gold }} />}
            {row.silver > 0 && <i className="s" style={{ flexGrow: row.silver }} />}
            {row.bronze > 0 && <i className="b" style={{ flexGrow: row.bronze }} />}
          </span>
          <span className="head" />
          <span className="tally"><b>{row.total}</b><small>{row.gold}·{row.silver}·{row.bronze}</small></span>
        </div>
      </div>
    </div>
  );
}

/** `embedded` inside Fun analytics, which carries the page heading. */
export function MedalRace({ embedded = false }: { embedded?: boolean }) {
  const [params, setParams] = useSearchParams();
  const scope = SCOPES.find(([k]) => k === params.get("scope"))?.[0] ?? "all";
  const event = EVENTS.find(([k]) => k === params.get("event"))?.[0] ?? "all";
  const { data, error, loading } = useDoc<RaceDoc>("page", `race-${scope}-${event}`);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(1);
  const [strike, setStrike] = useState(false);
  const frames = data?.frames ?? [];
  const last = frames.length - 1;
  const i = Math.min(step, Math.max(last, 0));

  const choose = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) { if (v === null || v === "all") next.delete(k); else next.set(k, v); }
    setParams(next, { replace: true });
    setStep(0); setPlaying(false); setStrike(false);
  };

  // Advance one competition per step while playing; stop on the last.
  useEffect(() => {
    if (!playing) return;
    if (i >= last) { setPlaying(false); return; }
    const t = window.setTimeout(() => setStep(i + 1), STEP_MS / speed);
    return () => window.clearTimeout(t);
  }, [playing, i, last, speed]);

  // On the last competition, once the arrows settle, the leader's arrow goes into the gold.
  useEffect(() => {
    setStrike(false);
    if (frames.length === 0 || i !== last) return;
    const t = window.setTimeout(() => setStrike(true), 900);
    return () => window.clearTimeout(t);
  }, [i, last, frames.length]);

  if (loading) return <div className="loading">Loading the medal race…</div>;
  if (error || !data) return <div className="problem">The medal race couldn't be loaded. Try again in a minute.</div>;

  const frame = frames[i];
  const who = (id: string) => data.archers_shown[id] ?? { name: id, state: null, vbf: false };
  const leader = frame?.rows[0];
  const play = () => { if (i >= last) { setStep(0); setStrike(false); } setPlaying(true); };

  return (
    <>
      <section className="board-head">
        {!embedded && <h1>Medal race</h1>}
        <p className={embedded ? "fun-lede" : undefined}>
          Every archer's medal tally growing competition by competition, from the first on record to the latest. Each arrow is
          one archer's medals; on the last competition the leader's arrow goes into the gold.<Info id="medal-race" />
        </p>
      </section>
      <div className="tabs" role="group" aria-label="Competitions">
        {SCOPES.map(([k, label]) => (
          <button key={k} type="button" className="pill" aria-pressed={scope === k} onClick={() => choose({ scope: k })}>{label}</button>
        ))}
      </div>
      <div className="tabs" role="group" aria-label="Event">
        {EVENTS.map(([k, label]) => (
          <button key={k} type="button" className="pill" aria-pressed={event === k} onClick={() => choose({ event: k })}>{label}</button>
        ))}
      </div>
      <section className="row1">
        <div className="card">
          {!frame ? <p className="empty">No medals on record for {data.label.toLowerCase()} in this scope.</p> : (
            <>
              <div className="race-head">
                <div>
                  <span className={`race-scope ${frame.scope}`}>{frame.scope === "national" ? "National" : "International"}</span>
                  <h3>{frame.competition}</h3>
                  <p className="sub">{fmtDate(frame.day)} · {frame.medals} medal{frame.medals === 1 ? "" : "s"} won here · competition {i + 1} of {frames.length}</p>
                </div>
                <div className="race-year" aria-hidden="true">{frame.day.slice(0, 4)}</div>
              </div>
              <div className={`race-stage${playing ? " running" : ""}${strike ? " struck" : ""}`}>
                <div className="lanes" style={{ height: `${LANES * 38}px` }}>
                  {frame.rows.map((row, rank) => (
                    <Lane key={row.id} row={row} rank={rank} max={frame.rows[0].total} name={who(row.id).name}
                      vbf={who(row.id).vbf} won={frame.winners.includes(row.id)} strike={strike && rank === 0} />
                  ))}
                </div>
                <svg className="race-target" viewBox="0 0 120 120" aria-hidden="true" focusable="false">
                  {["#F4F1E8", "#1F2330", "#1E88E5", "#E53935", "#F5C518"].map((fill, k) => (
                    <circle key={fill} cx={60} cy={60} r={58 - k * 11.5} fill={fill} />
                  ))}
                  <circle className="race-ring" cx={60} cy={60} r={12} fill="none" />
                </svg>
              </div>
              <div className="race-controls">
                <button type="button" className="race-play" onClick={() => (playing ? setPlaying(false) : play())}>
                  {playing ? "❚❚ Pause" : i >= last ? "↺ Replay" : "▶ Play"}
                </button>
                <input type="range" min={0} max={last} value={i} aria-label="Competition"
                  onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} />
                <div className="switch" role="group" aria-label="Speed">
                  {SPEEDS.map((s) => (
                    <button key={s} type="button" className="pill" aria-pressed={speed === s} onClick={() => setSpeed(s)}>{s}×</button>
                  ))}
                </div>
                <button type="button" className="pill" onClick={() => { setPlaying(false); setStep(last); }}>Skip to finish</button>
              </div>
              <p className="vh" aria-live="polite">
                {leader ? `After ${frame.competition}, ${who(leader.id).name} leads with ${leader.total} medals.` : ""}
              </p>
              {strike && data.champion && (
                <p className="race-champion">
                  <b>{who(data.champion.id).name}</b> tops {data.label.toLowerCase()} with {data.champion.total} medal{data.champion.total === 1 ? "" : "s"}:
                  {" "}{data.champion.gold} gold, {data.champion.silver} silver, {data.champion.bronze} bronze
                </p>
              )}
              <p className="sub race-key">
                <span><i className="g" />gold</span><span><i className="s" />silver</span><span><i className="b" />bronze</span>
                <span>· ties go to more golds, then silvers · {data.medals} medals, {data.archers} archers in all</span>
              </p>
            </>
          )}
        </div>
      </section>
    </>
  );
}
