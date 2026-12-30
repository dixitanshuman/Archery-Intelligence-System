import { VbfMark } from "../components/VbfMark";
import { Link, useParams, useSearchParams } from "react-router";
import { ArrowTarget } from "../charts/ArrowTarget";
import { GapHistory } from "../charts/GapHistory";
import { LeaderLines } from "../charts/LeaderLines";
import { RatingHistory } from "../charts/RatingHistory";
import { ScoreHistory } from "../charts/ScoreHistory";
import { SeedFinish } from "../charts/SeedFinish";
import { StandingChart } from "../charts/StandingChart";
import { AbroadCard } from "../components/AbroadCard";
import { FilterBar } from "../components/FilterBar";
import { Info } from "../components/Info";
import { MatchesTable } from "../components/MatchesTable";
import { MatchPlayCard } from "../components/MatchPlayCard";
import { RankingCard } from "../components/RankingCard";
import { RatingBlock } from "../components/RatingBlock";
import { ResultsTable } from "../components/ResultsTable";
import { StatTile } from "../components/StatTile";
import { TrendTile } from "../components/TrendTile";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtDate, fmtGap, fmtPct, fmtScore, ordinal } from "../lib/format";
import type { MethodId } from "../lib/method";
import type { ArcherDoc, ArrowBenchmarksDoc, ChampionsDoc, MethodDoc, VbfJoinedDoc } from "../types";
import { AgeChampions } from "../components/AgeChampions";
import { NotFound } from "./NotFound";

const HEADINGS: Record<string, string> = {
  score: "Score history",
  field: "Score and the leader",
  leader: "Gap to the leader",
  top8: "Against the top 8",
};
const HEADING_INFO: Record<string, MethodId> = {
  score: "score-history", field: "leader-lines", leader: "gap-to-leader", top8: "vs-top-8",
};

export function Archer() {
  const { aai } = useParams();
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useDoc<ArcherDoc>("archer", aai);
  const champions = useDoc<ChampionsDoc>("page", "champions");
  const arrowBench = useDoc<ArrowBenchmarksDoc>("page", "arrow-benchmarks");
  // The rating's look-back is published, so the Rated rounds tile names it rather than restating a literal.
  const method = useDoc<MethodDoc>("page", "method");
  // Only a squad member's page asks for the joining dates (a private document kept on the site).
  const joinedDoc = useDoc<VbfJoinedDoc>("page", data?.vbf ? "vbf-joined" : undefined);

  if (loading) return <div className="loading">Loading the archer…</div>;
  if (error === "not_found") return <NotFound />;
  if (error || !data) return <div className="problem">The archer couldn't be loaded. Try again in a minute.</div>;

  const category = data.categories.find((c) => c.key === params.get("cat")) ?? data.categories[0];
  if (!category) return <div className="problem">No results on record for this archer.</div>;
  const requested = params.get("filter") ?? "all";
  const filter = category.filters.includes(requested) ? requested : "all";
  const stats = category.stats[filter];
  const e = stats?.elimination ?? null;
  const rr = stats?.round_robin ?? null;
  const g = stats?.gap ?? null;
  const cons = stats?.consistency ?? null;
  const conv = stats?.conversion ?? null;
  const gapSub = !g ? "none measured in the last 2 years"
    : g.leader === null ? `${g.n} competition${g.n === 1 ? "" : "s"} in 2 years · needs 3`
    : `led ${g.led} of ${g.n} · last 2 years`;
  // Rated rounds is the rating's own count of counted rounds, the same number the leaderboard prints. It belongs
  // to the rating, not to a filter, so it holds still as the filter changes - as the rating card above it does.
  const rated = category.rating?.competitions ?? null;
  const ratingYears = method.data?.constants.rating_years;
  const ratedSub = rated === null ? "not rated in this category"
    : ratingYears ? `last ${ratingYears} year${ratingYears === 1 ? "" : "s"} · rounds, not events`
    : "rounds, not events";
  const chartParam = params.get("chart");
  const view = chartParam === "leader" || chartParam === "top8" || chartParam === "field" ? chartParam : "score";
  const historyMeasure = params.get("history") === "points" ? "points" : "score";
  const joinedVbf = data.vbf ? joinedDoc.data?.joined?.[data.aai_id] ?? null : null;
  // Lines switched off on Rating over time, kept in the address so a shared link shows the same chart.
  const hiddenLines = (params.get("hide") ?? "").split(",").filter(Boolean);
  const toggleLine = (key: string) => {
    const next = hiddenLines.includes(key) ? hiddenLines.filter((k) => k !== key) : [...hiddenLines, key];
    update({ hide: next.length ? next.join(",") : null });
  };
  const gapMedian = view === "leader" ? g?.leader ?? null : view === "top8" ? g?.top8 ?? null : null;

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  // Forward only: the archer's scores rated as an older age level, picked in the rating card and kept in the address.
  // The level the rating is actually measured at: a sub-junior on 70 m is benchmarked as a junior (70 m has no
  // sub-junior row), so the switch's "today" button says Junior, not Sub Junior.
  const benchLevel = (b: string | null | undefined) =>
    !b ? null : b.includes("(U-18)") ? "Sub Junior" : b.includes("(U-21)") ? "Junior" : b.includes("21 or above") ? "Senior" : null;
  // Never across distances: a 60 m recurve card has no switch, even if an older publish carries one.
  const projections = (category.rating?.projections ?? []).filter((p) => !p.distance);
  const asLevel = projections.find((p) => p.level.toLowerCase().replace(/\s+/g, "-") === params.get("as")) ?? null;
  const shownRating = asLevel && category.rating
    ? { ...category.rating, final_points: asLevel.final_points, peak: asLevel.peak, consistency: asLevel.consistency,
        form: asLevel.form, coverage: asLevel.coverage, benchmark: asLevel.benchmark, change: undefined,
        competitions: asLevel.competitions ?? category.rating.competitions,
        provisional: asLevel.competitions !== undefined ? asLevel.competitions < 3 : category.rating.provisional }
    : category.rating;

  const words = data.name.split(" ");
  const last = words.pop() ?? data.name;
  const lead = words.join(" ");

  return (
    <>
      <section className="hero">
        <div className={data.photo ? "who with-photo" : "who"}>
          {data.photo && <img className="portrait" src={data.photo} alt={`Photo of ${data.name}`} width={150} height={190} />}
          <div className="who-text">
          <div className="kicker">{category.label}{data.age_category ? ` · ${data.age_category}` : ""}{data.age_category && <Info id="ages" />}</div>
          <h1>{lead && <span className="first">{lead} </span>}<span className="last">{last}</span></h1>
          <div className="chips">
            <span>{data.aai_id}</span>
            {data.state && <span>{data.state}</span>}
            {data.age !== null && <span>Age {data.age}{data.date_of_birth ? ` · born ${fmtDate(data.date_of_birth)}` : ""}</span>}
            {data.world_rank && <span className="accent">World #{data.world_rank.rank}</span>}
            {data.vbf && <span className="accent vbf-chip"><VbfMark size={18} decorative />VBF squad</span>}
            {data.provisional_id && <span>Not on the AAI roster</span>}
            <Link className="chip-link" to={`/compare?a=${data.aai_id}&cat=${category.key}`}>Compare…</Link>
          </div>
          <div className="medals">
            <i className="g" />{data.medals.gold}<i className="s" />{data.medals.silver}<i className="b" />{data.medals.bronze}
            <em>national medals<Info id="medals" />{data.last_competed ? ` · last competed ${fmtDate(data.last_competed)}` : ""}</em>
          </div>
          </div>
        </div>
        <RatingBlock rating={shownRating} ageCategory={data.age_category} since={asLevel ? null : data.movement_since}
          levels={projections.length ? {
            current: benchLevel(category.rating?.benchmark) ?? data.age_category, ageNow: data.age_category, options: projections.map((p) => p.level), value: asLevel?.level ?? null,
            from: asLevel?.distance ?? null,
            onChange: (level) => update({ as: level ? level.toLowerCase().replace(/\s+/g, "-") : null }),
          } : undefined} />
      </section>

      {data.categories.length > 1 && (
        <div className="tabs" role="group" aria-label="Categories">
          {data.categories.map((c) => (
            <button key={c.key} type="button" className="pill" aria-pressed={c.key === category.key}
              onClick={() => update({ cat: c.key, filter: null, as: null })}>{c.label}</button>
          ))}
        </div>
      )}

      <FilterBar available={category.filters} value={filter}
        onChange={(f) => update({ filter: f === "all" ? null : f })} />

      <section className="kpis">
        <StatTile label="Best · 12 months" info="best" value={fmtScore(stats?.best_12m?.score)}
          sub={stats?.best_12m ? `${stats.best_12m.competition} · ${fmtDate(stats.best_12m.day)}` : "no full round in 12 months"} />
        <StatTile label="Best ever" info="best" value={fmtScore(stats?.best_all?.score)}
          sub={stats?.best_all ? fmtDate(stats.best_all.day) : undefined} />
        <StatTile label="Rated rounds" info="provisional" value={rated === null ? DASH : String(rated)} sub={ratedSub} />
        <TrendTile key={`${category.key}:${filter}`} yearly={stats?.yearly ?? []} />
        <StatTile label="Standard Deviation" info="standard-deviation" value={cons ? `±${fmtScore(cons.sd)}` : DASH}
          sub={cons ? `points · latest ${cons.rounds} rounds · ${fmtScore(cons.cv)}% of the mean` : "needs 4 rounds"} />
        <StatTile label="Qual. arrow avg" info="arrow-average" value={fmtArrow(stats?.qual_arrow_avg?.value)}
          sub={stats?.qual_arrow_avg ? `${stats.qual_arrow_avg.rounds} rounds · last 12 months` : "no round in 12 months"} />
        <StatTile label="Gap to leader" info="gap-to-leader" value={fmtGap(g?.leader)} sub={gapSub} />
        <StatTile label="Gap to Top 8" info="vs-top-8" value={fmtGap(g?.top8)}
          sub={g && g.top8 !== null ? `median of ${g.n} · last 2 years` : gapSub} />
        <StatTile label="Elimination" info="elimination" value={fmtPct(e?.win_pct)} unit="%"
          sub={e ? `${e.wins}–${e.losses}${e.win_pct === null ? " · win % from 6 matches" : ""}${e.shoot_offs ? ` · shoot-offs ${e.shoot_off_wins}/${e.shoot_offs}` : ""}` : "no matches"} />
        <StatTile label="Round robin" info="round-robin" value={fmtPct(rr?.win_pct)} unit="%"
          sub={rr ? `${rr.wins}–${rr.losses} in selection trials${rr.win_pct === null ? " · win % from 6 matches" : ""}` : "no round-robin matches"} />
      </section>

      <section className="row2">
        <div className="card">
          <h3>{HEADINGS[view]}<Info id={HEADING_INFO[view]} /></h3>
          <div className="switch" role="group" aria-label="Chart">
            {([["score", "Score"], ["field", "Score & leader"], ["leader", "Gap to leader"], ["top8", "Gap to Top 8"]] as const).map(([key, label]) => (
              <button key={key} type="button" className="pill" aria-pressed={view === key}
                onClick={() => update({ chart: key === "score" ? null : key })}>{label}</button>
            ))}
          </div>
          {view === "score" ? (
            <>
              <p className="sub">Every full 720 round, against the scores that qualify at world events</p>
              <div className="legend">
                <span><i className="lg-dot" />National</span>
                <span><i className="lg-ring" />International</span>
                <span><i className="lg-line" />Form · mean of the latest 4</span>
                <span><i className="lg-dash" />World qualifying score</span>
              </div>
              <ScoreHistory results={category.results} formLine={stats?.form_line ?? []}
                worldLines={category.world_lines} filter={filter} best={stats?.best_all ?? null} />
            </>
          ) : view === "field" ? (
            <>
              <p className="sub">Their score against the best score of everyone else in the same field, shaded where they led or trailed</p>
              <div className="legend">
                <span><i className="lg-line" />{data.name}</span>
                <span><i className="lg-dot" />National</span>
                <span><i className="lg-ring" />International</span>
                <span><i className="lg-lead" />Leader · the runner-up when they led</span>
                <span><i className="lg-t8" />Top-8 average</span>
                <span><i className="lg-led" />Led</span>
                <span><i className="lg-behind" />Behind</span>
              </div>
              <LeaderLines results={category.results} filter={filter} />
            </>
          ) : (
            <>
              <p className="sub">{view === "leader"
                ? "Points from the best other score in the same field; above 0 means they led"
                : "Points from the mean of the field's top 8 scores; above 0 means ahead of it"}</p>
              <div className="legend">
                <span><i className="lg-dot" />National</span>
                <span><i className="lg-ring" />International</span>
                <span><i className="lg-zero" />{view === "leader" ? "Leader" : "Top-8 average"}</span>
                {gapMedian !== null && <span><i className="lg-dash" />Median · last 2 years</span>}
              </div>
              <GapHistory results={category.results} filter={filter} measure={view}
                median={gapMedian} />
            </>
          )}
        </div>
        <div className="card">
          <h3>Arrow average<Info id="arrow-average" /></h3>
          <p className="sub">Where the average arrow lands, by stage</p>
          <ArrowTarget qual={stats?.qual_arrow_avg?.value ?? null} roundRobin={rr?.arrow_avg?.value ?? null}
            matches={e?.arrow_avg?.value ?? null} setOnly={e?.set_points_only ?? 0}
            benchmarks={arrowBench.data?.[category.key] ?? []} />
        </div>
      </section>

      {(() => {
        // Rating over time, full width, directly above Age and the champions.
        const hasHistory = (category.rating_history?.length ?? 0) > 0;
        const hasAge = Boolean(category.age_curve && champions.data?.[category.key]);
        if (!hasHistory && !hasAge) return null;
        return (
          <>
            {hasHistory && (
            <section className="row1">
            <div className="card">
              <h3>Rating over time<Info id="rating-history" /></h3>
              <div className="switch" role="group" aria-label="Rating over time scale">
                {([["score", "Score"], ["points", "Rating & points"]] as const).map(([key, label]) => (
                  <button key={key} type="button" className="pill" aria-pressed={historyMeasure === key}
                    onClick={() => update({ history: key === "score" ? null : key })}>{label}</button>
                ))}
              </div>
              <p className="sub">{historyMeasure === "points"
                ? "The rating (Final Points) and its Peak, Consistency and Form points at the end of each quarter, and now"
                : "The 720 score behind Peak, Consistency and Form at the end of each quarter, and now"} · the rating ignores the competition filter</p>
              <div className="legend lg-toggles" role="group" aria-label="Lines shown">
                {([...(historyMeasure === "points" ? [["rating", "Rating"]] : []),
                  ["peak", "Peak"], ["consistency", "Consistency"], ["form", "Form"]] as [string, string][]).map(([key, label]) => (
                  <button key={key} type="button" className="lg-toggle" aria-pressed={!hiddenLines.includes(key)}
                    title={hiddenLines.includes(key) ? `Show ${label}` : `Hide ${label}`} onClick={() => toggleLine(key)}>
                    <i className={`lg-${key}`} />{label}
                  </button>
                ))}
                <span><i className="lg-dash" />{historyMeasure === "points" ? "World line points" : "World qualifying score"}</span>
                {joinedVbf && <span><i className="lg-join-vbf" />Joined VBF</span>}
              </div>
              <RatingHistory history={category.rating_history ?? []} measure={historyMeasure}
                worldLines={category.world_lines} hidden={hiddenLines} joined={joinedVbf} />
              {data.vbf && joinedVbf && category.rating_history?.length && joinedVbf < category.rating_history[0].day && (
                <p className="dt">Joined VBF on {fmtDate(joinedVbf)}, before this history begins.</p>
              )}
            </div>
            </section>
            )}
            {hasAge && category.age_curve && champions.data?.[category.key] && (
            <section className="row1">
            <div className="card">
              <h3>Age and the champions<Info id="age-curve" /></h3>
              <AgeChampions name={data.name} eventKey={category.key} age={category.age_curve} champions={champions.data[category.key]} />
            </div>
            </section>
            )}
          </>
        );
      })()}

      <RankingCard id={data.aai_id} name={data.name} category={category.key}
        measure={params.get("ranking") === "points" ? "points" : "rank"}
        onMeasure={(m) => update({ ranking: m === "rank" ? null : m })} />

      <section className="row2 even">
        <div className="card">
          <h3>Where they stand<Info id="standing" /></h3>
          <p className="sub">Their season's best against every archer's season best in the national field</p>
          {stats?.standing ? (
            <>
              <p className="standing-line">
                <b>{ordinal(stats.standing.seasons[0].rank)}</b> of {stats.standing.seasons[0].of} in {stats.standing.seasons[0].season}
                {" · "}season best {fmtScore(stats.standing.seasons[0].best)}
              </p>
              <StandingChart standing={stats.standing} />
              {stats.standing.seasons.length > 1 && (
                <table className="mini">
                  <tbody>
                    {stats.standing.seasons.map((s) => (
                      <tr key={s.season}><td>{s.season}</td><td className="n">{fmtScore(s.best)}</td><td className="n">{ordinal(s.rank)} of {s.of}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          ) : <p className="empty">No national result for this filter.</p>}
        </div>
        <div className="card">
          <h3>Qualification → finish<Info id="qualification-finish" /></h3>
          <p className="sub">{conv
            ? `Finished above their seed in ${conv.better} of ${conv.n}, level in ${conv.same} · median ${fmtGap(conv.median_move)} places`
            : "Where they qualified against where they finished"}</p>
          <SeedFinish key={`${category.key}:${filter}`} results={category.results} filter={filter} />
        </div>
      </section>

      <section className="row2 even">
        <div className="card">
          <h3>Match play<Info id="match-play" /></h3>
          <p className="sub">Won and lost by round · close means within two set points or three arrow points</p>
          <MatchPlayCard play={stats?.match_play ?? null} elimination={e} cat={category.key} />
        </div>
        <div className="card">
          <h3>Abroad<Info id="abroad" /></h3>
          <p className="sub">World Archery events: qualifying, finishes and the record against each nation</p>
          <AbroadCard abroad={stats?.abroad ?? null} />
        </div>
      </section>

      <section className="row1">
        <div className="card">
          <h3>Results<Info id="results" /></h3>
          <p className="sub">Qualification rank → where they finished{filter !== "all" ? "" : ` · ${DASH} means none on record`}</p>
          <ResultsTable rows={category.results.filter((r) => r.filters.includes(filter))} />
        </div>
      </section>

      <section className="row1">
        <div className="card">
          <h3>Matches<Info id="results" /></h3>
          <p className="sub">Every elimination match, newest first · byes are not matches</p>
          <MatchesTable key={`${category.key}:${filter}`} matches={category.matches ?? []} filter={filter} cat={category.key} />
        </div>
      </section>
    </>
  );
}
