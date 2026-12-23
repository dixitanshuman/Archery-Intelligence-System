import { useState } from "react";
import { Info } from "../components/Info";
import { EventBoards } from "../components/EventBoards";
import { SquadRanking } from "../components/SquadRanking";
import { SquadRange } from "../components/SquadRange";
import { WatchList } from "../components/WatchList";
import { VbfMark } from "../components/VbfMark";
import { Link, useSearchParams } from "react-router";
import { GROUPINGS, groupMembers, groupingOf } from "../lib/squadGroups";
import { DISTANCES, LEVELS, filterLabel, filterOf, filterSquad, isFiltered, levelBoards, type SquadMode } from "../lib/squadFilter";
import { useDoc } from "../lib/api";
import { DASH, fmtDate, fmtScore, ordinal } from "../lib/format";
import type { SquadDoc } from "../types";

function Finish({ finish, medal }: { finish: number | null; medal: string | null }) {
  if (medal) return <span className={`md ${medal.toLowerCase()}`}>{medal}</span>;
  return finish ? <>{ordinal(finish)}</> : <>{DASH}</>;
}

export function Squad() {
  const { data: full, error, loading } = useDoc<SquadDoc>("page", "squad");
  const [levelsOpen, setLevelsOpen] = useState(false);
  const [boardsBy, setBoardsBy] = useState<"level" | "event">("level");
  const [params, setParams] = useSearchParams();
  const filter = filterOf(params);
  const grouping = groupingOf(params.get("group"), filter.mode);
  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key); else next.set(key, value);
    setParams(next, { replace: true });
  };
  const setGrouping = (g: string) => set("group", g === filter.mode ? null : g);
  /** Switching between level and distance starts the new mode at All, and the members follow it. */
  const setMode = (mode: SquadMode) => {
    const next = new URLSearchParams(params);
    for (const k of ["by", "level", "dist", "group"]) next.delete(k);
    if (mode === "distance") next.set("by", "distance");
    setParams(next, { replace: true });
  };
  if (loading) return <div className="loading">Loading the squad…</div>;
  if (error || !full) return <div className="problem">The squad couldn't be loaded. Try again in a minute.</div>;
  const data = filterSquad(full, filter);
  const filtered = isFiltered(filter);
  const levelKey = LEVELS.find((l) => l.value === filter.level)?.key ?? null;
  return (
    <>
      <section className="board-head">
        <h1 className="with-mark"><VbfMark size={56} decorative />VBF squad</h1>
        {filtered && <p className="filter-note">Showing <b>{filterLabel(filter)}</b>: {data.members.length} of {full.members.length} members with results, in every section below.</p>}
        <p>{full.roster ?? full.members.length} members, from the VBF profile workbook that Rita Reporter uses, matched on AAI id. Ratings are the BullsAi rating (Final Points).</p>
        {(data.no_results?.length ?? 0) > 0 && (
          <p>No results on record yet: {data.no_results!.map((p) => `${p.name} (${p.id})`).join(", ")}.</p>
        )}
      </section>
      <div className="filters squad-filter">
        <label id="sf-mode">View by</label>
        <div className="switch" role="group" aria-labelledby="sf-mode">
          <button type="button" className="pill" aria-pressed={filter.mode === "level"} onClick={() => setMode("level")}>Level</button>
          <button type="button" className="pill" aria-pressed={filter.mode === "distance"} onClick={() => setMode("distance")}>Distance</button>
        </div>
        <span className="sf-sep" aria-hidden="true" />
        {filter.mode === "level" ? (
          <div className="switch" role="group" aria-label="Level">
            <button type="button" className="pill" aria-pressed={levelKey === null} onClick={() => set("level", null)}>All levels</button>
            {LEVELS.map((l) => (
              <button key={l.key} type="button" className="pill" aria-pressed={levelKey === l.key} onClick={() => set("level", l.key)}>{l.label}</button>
            ))}
          </div>
        ) : (
          <div className="switch" role="group" aria-label="Distance">
            <button type="button" className="pill" aria-pressed={filter.distance === null} onClick={() => set("dist", null)}>All distances</button>
            {DISTANCES.map((d) => (
              <button key={d} type="button" className="pill" aria-pressed={filter.distance === d} onClick={() => set("dist", String(d))}>{d} m</button>
            ))}
          </div>
        )}
      </div>
      {data.events && data.events.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>The squad<Info id="squad" /></h3>
            <p className="sub">
              {boardsBy === "level"
                ? "Each age level's squad archers by BullsAi rating, best first, in every event they are rated in, against the world levels"
                : "Each event's squad archers by BullsAi rating, best first, against the world levels"} · rebuilt with every new competition
            </p>
            <div className="switch boards-switch" role="group" aria-label="Boards by">
              <button type="button" className="pill" aria-pressed={boardsBy === "level"} onClick={() => setBoardsBy("level")}>By level</button>
              <button type="button" className="pill" aria-pressed={boardsBy === "event"} onClick={() => setBoardsBy("event")}>By event</button>
              {boardsBy === "level" && (
                <button type="button" className="pill lv-toggle" aria-expanded={levelsOpen} onClick={() => setLevelsOpen(!levelsOpen)}>
                  {levelsOpen ? "− Collapse: one board per level" : "+ Expand: by bow and gender"}
                </button>
              )}
            </div>
            {boardsBy === "event" ? <EventBoards events={data.events.map((e) => ({ ...e, link: `/leaderboards?cat=${e.key}` }))} />
              : levelsOpen ? <EventBoards groups={levelBoards(data, filter)} />
              : <EventBoards events={levelBoards(data, filter).map((g) => ({
                  key: `level-${g.level}`, label: g.level,
                  rows: g.boards.flatMap((b) => b.rows).sort((a, b) => (b.rating ?? -1) - (a.rating ?? -1) || a.name.localeCompare(b.name)),
                }))} />}
          </div>
        </section>
      )}
      {data.members.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>National ranking since joining VBF<Info id="national-ranking" /></h3>
            <p className="sub">Each member's place in the Indian Archery ranking, month by month, first place at the top · all age levels together</p>
            <SquadRanking members={data.members} />
          </div>
        </section>
      )}
      {data.watch && (
        <section className="row1">
          <div className="card">
            <h3>Watch-list<Info id="watch" /></h3>
            <p className="sub">What to look at first · rebuilt with every new competition</p>
            <WatchList watch={data.watch} />
          </div>
        </section>
      )}
      {data.latest && (
        <section className="row1">
          <div className="card">
            <h3>Latest squad competition<Info id="squad" /></h3>
            <p className="sub">{data.latest.competition} · {fmtDate(data.latest.day)}</p>
            {data.latest.rows.length === 0 ? <p className="empty">No {filterLabel(filter)} squad archer shot this competition.</p> : (
            <div className="table-wrap">
              <table aria-label="Latest squad competition">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Score</th><th>Rank → Finish</th></tr></thead>
                <tbody>
                  {data.latest.rows.map((r) => (
                    <tr key={`${r.id}:${r.category}`}>
                      <td><Link to={`/archer/${r.id}?cat=${r.category}`}>{r.name}</Link></td>
                      <td className="muted">{r.label}</td>
                      <td className="n">{fmtScore(r.score)}{r.rounds > 1 && <span className="calc">avg of {r.rounds}</span>}</td>
                      <td>{r.rank ? `Q${r.rank}` : DASH} → <Finish finish={r.finish} medal={r.medal} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </div>
        </section>
      )}
      {data.lineup && (
        <section className="row1">
          <div className="card range-card">
            <h3>The squad on the range<Info id="squad-range" /></h3>
            <p className="sub">Each level's events side by side, Recurve Men, Recurve Women, Compound Men, Compound Women · each lane's best three on the line, as its team · the rest in reserve · rebuilt with every new competition</p>
            <SquadRange lineup={data.lineup} levels={new Map(full.members.map((m) => [m.id, m.level ?? null]))} only={filter.level} />
          </div>
        </section>
      )}
      <section className="row1">
        <div className="card">
          <h3>Members<Info id="squad" /></h3>
          <p className="sub">Each archer's main category is the one they shot most recently; rank is that category's leaderboard rank</p>
          <div className="switch" role="group" aria-label="Group members by">
            {GROUPINGS.map((g) => (
              <button key={g.key} type="button" className="pill" aria-pressed={grouping === g.key}
                onClick={() => setGrouping(g.key)}>{g.label}</button>
            ))}
          </div>
          {data.members.length === 0 ? <p className="empty">{filtered ? `No ${filterLabel(filter)} squad member has a result on record.` : "No squad member has a result on record."}</p> : (
            <div className="table-wrap">
              <table aria-label="Squad members">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Rating<Info id="rating" /></th><th className="n">Rank</th><th className="n">Form<Info id="rating" /></th><th>Latest result</th></tr></thead>
                {groupMembers(data.members, grouping).map((group) => (
                <tbody key={group.name ?? "all"}>
                  {group.name !== null && (
                    <tr className="group-row"><th colSpan={6} scope="rowgroup">{group.name}<span className="group-n">{group.members.length}</span></th></tr>
                  )}
                  {group.members.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <Link to={`/archer/${m.id}?cat=${m.category}`}>{m.name}</Link>
                        <div className="dt">{[m.state, m.age !== null ? `age ${m.age}` : null].filter(Boolean).join(" · ") || DASH}</div>
                      </td>
                      <td>{m.label}{m.others.length > 0 && <div className="dt">also {m.others.join(", ")}</div>}</td>
                      <td className="n"><b>{fmtScore(m.rating)}</b>{m.provisional && <div className="dt">provisional</div>}</td>
                      <td className="n">{m.rank ?? DASH}</td>
                      <td className="n">{fmtScore(m.form?.score)}{m.form?.points != null && <div className="dt">{fmtScore(m.form.points)} pts</div>}</td>
                      <td>
                        {m.latest ? (
                          <>
                            <div className="cn">{m.latest.competition}</div>
                            <div className="dt">{fmtDate(m.latest.day)} · {m.latest.score !== null ? fmtScore(m.latest.score) : "one distance"} · <Finish finish={m.latest.finish} medal={m.latest.medal} /></div>
                          </>
                        ) : DASH}
                      </td>
                    </tr>
                  ))}
                </tbody>
                ))}
              </table>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
