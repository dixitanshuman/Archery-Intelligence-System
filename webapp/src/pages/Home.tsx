import { VbfMark } from "../components/VbfMark";
import { Link } from "react-router";
import { Info } from "../components/Info";
import { SearchBox } from "../components/SearchBox";
import { useDoc } from "../lib/api";
import { fmtDate, fmtGap, fmtScore } from "../lib/format";
import type { HomeDoc } from "../types";

export function Home() {
  const { data, error } = useDoc<HomeDoc>("page", "home");
  return (
    <>
      <section className="home">
        <h1>Find an archer</h1>
        <p>Every Indian archer with a result on record, national and international: their rating, their numbers and every competition.</p>
        <SearchBox big />
      </section>
      {error && (
        <section className="row1"><p className="empty">Home's summaries couldn't be loaded. Try again in a minute.</p></section>
      )}
      {data?.latest && (
        <section className="row1">
          <div className="card">
            <h3>Latest podiums<Info id="home" /></h3>
            <p className="sub">
              {[data.latest.competition, data.latest.type, fmtDate(data.latest.day), "the most recently added competition"]
                .filter(Boolean).join(" · ")}
            </p>
            {data.latest.events.length === 0 ? (
              <p className="empty">
                No podiums: {data.latest.competition}{data.latest.type ? `, a ${data.latest.type},` : ""} has no medals on record. Selection trials award places in the team, not medals.
              </p>
            ) : (
              <div className="podiums">
                {data.latest.events.map((ev) => (
                  <div className="pod" key={ev.label}>
                    <h4>{ev.label}</h4>
                    <ol>
                      {ev.podium.map((p) => (
                        <li key={`${p.medal}:${p.name}`}>
                          <span className={`md ${p.medal.toLowerCase()}`}>{p.medal}</span>
                          {p.id ? <Link to={`/archer/${p.id}?cat=${ev.category}`}>{p.name}</Link> : p.name}{p.vbf && <VbfMark />}
                        </li>
                      ))}
                    </ol>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
      {data && data.top.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>Top rated<Info id="home" /></h3>
            <p className="sub">The BullsAi rating (Final Points), top 5 in each category · <Link to="/leaderboards">every leaderboard</Link></p>
            <div className="tops">
              {data.top.map((c) => (
                <div className="top" key={c.key}>
                  <h4><Link to={`/leaderboards?cat=${c.key}`}>{c.label}</Link></h4>
                  <ol>
                    {c.rows.map((r) => (
                      <li key={r.id}>
                        <span className="rk">{r.rank}</span>
                        <span><Link to={`/archer/${r.id}?cat=${c.key}`}>{r.name}</Link>{r.vbf && <VbfMark />}</span>
                        <b>{fmtScore(r.rating)}</b>
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
      {data && data.risers.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>Biggest risers<Info id="home" /></h3>
            <p className="sub">Ranked archers whose Form points most exceed their Consistency points</p>
            <div className="table-wrap">
              <table aria-label="Biggest risers">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Form pts</th><th className="n">Consistency pts</th><th className="n">Rise (pts)</th><th className="n">Rating</th></tr></thead>
                <tbody>
                  {data.risers.map((r) => (
                    <tr key={`${r.id}:${r.category}`}>
                      <td><Link to={`/archer/${r.id}?cat=${r.category}`}>{r.name}</Link>{r.vbf && <VbfMark />}</td>
                      <td className="muted">{r.label}</td>
                      <td className="n">{fmtScore(r.form)}</td>
                      <td className="n">{fmtScore(r.consistency)}</td>
                      <td className="n"><b>{fmtGap(r.rise)}</b></td>
                      <td className="n">{fmtScore(r.rating)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
