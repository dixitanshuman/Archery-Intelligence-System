import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { RankHistory } from "../charts/RankHistory";
import { useDoc } from "../lib/api";
import { DASH, fmtDate } from "../lib/format";
import { RANK_CATEGORIES, editions, rankHistory, sinceJoining, today, type RankPoint, type SinceJoining } from "../lib/nationalRanking";
import type { NationalRankingDoc, SquadMember, VbfJoinedDoc } from "../types";

interface Line { id: string; name: string; category: string; label: string; history: RankPoint[]; since: SinceJoining }

/** "▲ 12", "▼ 4" or "=": places moved, with the words for a screen reader. */
export function Places({ gained }: { gained: number | null }) {
  if (gained === null) return <>{DASH}</>;
  const cls = gained > 0 ? "up" : gained < 0 ? "down" : "eq";
  const words = gained === 0 ? "no change" : `${Math.abs(gained)} places ${gained > 0 ? "up" : "down"}`;
  return (
    <span className={`mv ${cls}`} title={words}>
      <span aria-hidden="true">{gained === 0 ? "=" : `${gained > 0 ? "▲" : "▼"} ${Math.abs(gained)}`}</span><span className="vh">{words}</span>
    </span>
  );
}

const place = (p: RankPoint | null) => (p?.rank ? <>#{p.rank}<span className="calc">of {p.of}</span></> : <>{DASH}</>);

/** Every squad member's national ranking month by month, with the day they joined VBF marked. */
export function SquadRanking({ members }: { members: Pick<SquadMember, "id" | "name" | "category">[] }) {
  const ranking = useDoc<NationalRankingDoc>("page", "national-ranking");
  const dates = useDoc<VbfJoinedDoc>("page", "vbf-joined");
  const [table, setTable] = useState(false);
  const [params, setParams] = useSearchParams();
  if (ranking.loading || dates.loading) return <p className="empty">Loading the national ranking…</p>;
  if (!ranking.data) return <p className="empty">The national ranking hasn't been published yet.</p>;
  const doc = ranking.data;
  const day = today();
  const all = editions(doc, day);
  if (all.length === 0) return <p className="empty">No edition of the national ranking yet.</p>;

  // One bow and gender at a time keeps the section short; the choice sits in the address, so a link shares it.
  const groups = RANK_CATEGORIES.map((c) => ({ ...c, n: members.filter((m) => m.category.startsWith(c.key)).length })).filter((g) => g.n > 0);
  const asked = params.get("event")?.toUpperCase();
  const chosen = asked === "ALL" ? "ALL" : (groups.find((g) => g.key === asked) ?? groups[0])?.key;
  const choose = (key: string) => {
    const next = new URLSearchParams(params);
    next.set("event", key.toLowerCase());
    setParams(next, { replace: true, preventScrollReset: true });
  };

  const lines: Line[] = members.filter((m) => chosen === "ALL" || m.category.slice(0, 2) === chosen).map((m) => {
    const category = m.category.slice(0, 2);
    const history = rankHistory(doc, m.id, category, day);
    return { id: m.id, name: m.name, category, label: RANK_CATEGORIES.find((c) => c.key === category)?.label ?? category,
      history, since: sinceJoining(history, dates.data?.joined[m.id] ?? null) };
  }).sort((a, b) => (a.since.now?.rank ?? Infinity) - (b.since.now?.rank ?? Infinity) || a.name.localeCompare(b.name));
  const on = lines.filter((l) => l.history.length > 0);
  const off = lines.filter((l) => l.history.length === 0);
  const measured = on.filter((l) => l.since.gained !== null);
  const up = measured.filter((l) => (l.since.gained as number) > 0).length;
  const down = measured.filter((l) => (l.since.gained as number) < 0).length;

  return (
    <>
      <div className="switch" role="group" aria-label="National ranking event">
        {groups.map((g) => (
          <button key={g.key} type="button" className="pill" aria-pressed={chosen === g.key} title={g.label}
            onClick={() => choose(g.key)}>{g.key}<span className="vh"> {g.label}</span> · {g.n}</button>
        ))}
        {groups.length > 1 && <button type="button" className="pill" aria-pressed={chosen === "ALL"} onClick={() => choose("all")}>All · {members.length}</button>}
      </div>
      <div className="switch" role="group" aria-label="National ranking view">
        <button type="button" className="pill" aria-pressed={!table} onClick={() => setTable(false)}>Charts</button>
        <button type="button" className="pill" aria-pressed={table} onClick={() => setTable(true)}>Table</button>
      </div>
      {measured.length > 0 && (
        <p className="nr-lede">
          Of the {measured.length} who were on the list the day they joined, <b>{up}</b> {up === 1 ? "is" : "are"} higher now
          and <b>{down}</b> {down === 1 ? "is" : "are"} lower. Read early ranks with care: results before August 2024 aren't in the
          archive, so the lists of 2024 and 2025 were shorter and rested on fewer events.
        </p>
      )}
      {table ? (
        <div className="table-wrap">
          <table aria-label="National ranking since joining VBF">
            <thead><tr><th>Archer</th><th>Event</th><th>Joined VBF</th><th className="n">On joining</th><th className="n">Best since</th><th className="n">Now</th><th className="n">Change</th></tr></thead>
            <tbody>
              {on.map((l) => (
                <tr key={l.id}>
                  <td><Link to={`/archer/${l.id}`}>{l.name}</Link></td>
                  <td className="muted">{l.label}</td>
                  <td>{l.since.joined ? fmtDate(l.since.joined) : DASH}</td>
                  <td className="n">{place(l.since.at)}</td>
                  <td className="n">{l.since.best ? <>#{l.since.best.rank}<span className="calc">{fmtDate(l.since.best.edition)}</span></> : DASH}</td>
                  <td className="n"><b>{place(l.since.now)}</b></td>
                  <td className="n"><Places gained={l.since.gained} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <div className="legend">
            <span><i className="lg-before" />Before joining VBF</span>
            <span><i className="lg-line" />Since joining</span>
            <span><i className="lg-join" />The day they joined</span>
          </div>
          <div className="nr-grid">
            {on.map((l) => (
              <article key={l.id} className="nr-cell">
                <h4><Link to={`/archer/${l.id}`}>{l.name}</Link> <span>{l.label}</span></h4>
                <p className="nr-move">
                  {l.since.at ? <>#{l.since.at.rank} on joining, <b>{l.since.now ? `#${l.since.now.rank} now` : "off the list now"}</b> <Places gained={l.since.gained} /></>
                    : <><b>{l.since.now ? `#${l.since.now.rank} now` : "Off the list now"}</b>{l.since.best && <>, best #{l.since.best.rank}</>}</>}
                </p>
                <RankHistory history={l.history} joined={l.since.joined} compact span={[all[0], all[all.length - 1]]} name={l.name} />
                <p className="dt">{l.since.joined === null ? "Joining date not on record"
                  : `Joined ${fmtDate(l.since.joined)}${l.since.joined < all[0] ? ", before the ranking starts" : l.since.at ? "" : ", not on the list then"}`}</p>
              </article>
            ))}
          </div>
        </>
      )}
      {off.length > 0 && <p className="sub">Never on the list: {off.map((l) => l.name).join(", ")}.</p>}
    </>
  );
}
