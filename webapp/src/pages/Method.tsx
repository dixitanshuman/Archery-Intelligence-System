import { useEffect, type ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { FILTER_LABELS } from "../../server/filters";
import { useDoc } from "../lib/api";
import { fmtGap, fmtScore, worldLineLabel } from "../lib/format";
import { METHOD_GROUPS, methodTitle, ratingConstants, type MethodId } from "../lib/method";
import {
  absenceProse, blendProse, consistencyProse, formProse, peakProse, recentVersusForm, tailProse,
} from "../lib/ratingProse";
import type { MethodDoc } from "../types";

function Section({ id, target, where, children }: { id: MethodId; target: string; where?: string; children: ReactNode }) {
  return (
    <section id={id} className={id === target ? "msec hit" : "msec"} aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>{methodTitle(id)}</h2>
      {children}
      {where && <p className="where">Where you see it: {where}</p>}
    </section>
  );
}

function See({ id, children }: { id: MethodId; children: ReactNode }) {
  return <Link to={{ hash: id }}>{children}</Link>;
}

/** The four world lines, by the label they are printed with (see worldLineLabel). */
const LINE_ORDER = ["#1", "#3", "#8", "#32"];

export function Method() {
  const { data, error, loading } = useDoc<MethodDoc>("page", "method");
  const { hash } = useLocation();
  const target = decodeURIComponent(hash.slice(1));

  useEffect(() => {
    if (data && target) document.getElementById(target)?.scrollIntoView({ block: "start" });
  }, [data, target]);

  if (loading) return <div className="loading">Loading How we measure…</div>;
  if (error || !data) return <div className="problem">This page couldn't be loaded. Try again in a minute.</div>;
  const c = data.constants;
  const rm = ratingConstants(data.constants);
  const national = ["nrt", "trial", "nationals", "final_nrt", "khelo", "national_games"] as const;
  const international = ["olympics", "world_ch", "world_cup", "continental", "other_intl"] as const;

  return (
    <>
      <section className="board-head">
        <h1>How we measure</h1>
        <p>
          What every number and chart on this site means, how it is calculated and when it is left blank.
          The (i) beside a number or chart opens the part that explains it. The thresholds quoted here are read
          from the code that computes the numbers, so this page always agrees with them.
        </p>
      </section>
      <div className="method">
        <nav className="mtoc" aria-label="Contents">
          {METHOD_GROUPS.map((g) => (
            <div key={g.title}>
              <h3>{g.title}</h3>
              <ul>
                {g.sections.map((s) => (
                  <li key={s.id}><Link to={{ hash: s.id }} aria-current={s.id === target ? "location" : undefined}>{s.title}</Link></li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="mbody">
          <h2 className="mgroup">The rating</h2>
          <Section id="rating" target={target} where="the archer page's rating block, Leaderboards, Home, Squad and Compare">
            <p>
              The rating, Final Points, is BullsAi's own measure of how an archer's recent qualification scores compare
              with the scores that qualify at world events. It is not the AAI ranking. It is calculated from three
              measures, taken over the counted scores of the last {c.rating_years} years, national and international
              together:
            </p>
            <ul>
              <li><b>Peak</b>: {peakProse(rm)}</li>
              <li><b>Consistency</b>: {consistencyProse(rm)}</li>
              <li><b>Form</b>: {formProse(rm)}</li>
            </ul>
            <p>
              Each measure is converted into <See id="points">benchmark points</See>. {blendProse(rm)}
            </p>
            {absenceProse(rm) && <p>{absenceProse(rm)}</p>}
            <p>
              There is one rating per archer per category, and it ignores the competition filter. It is the same computation as the
              performance workbooks, so the number here and the one in the workbook always match.
            </p>
          </Section>
          <Section id="rating-history" target={target} where="the archer page's Rating over time chart">
            <p>
              The chart shows Peak, Consistency and Form points as they stood at the end of each quarter over the last
              three years, with today's rating as the last point. Each point is the rating recomputed as of that day:
              the same model, the same {c.rating_years}-year look-back and Form window, and the archer's age group on
              that day, using only the scores shot by then. So a point is what this page would have shown on that day.
            </p>
            <p>
              A quarter in which a measure could not be computed leaves a gap in that line rather than a drop to zero.
              Form rising above Consistency means they are shooting above their own recent level; Peak sets the ceiling
              they have reached.
            </p>
          </Section>
          <Section id="points" target={target} where="the three bars and the world level line under the rating">
            <p>
              Each benchmark row has four anchors: the scores that qualified <b>1st, 3rd, 8th and 32nd</b> at world events earn
              <b> 100, 90, 75 and 50</b> points. Peak, Consistency and Form each have their own anchors.
            </p>
            <ul>
              <li>Between two anchors, points rise in a straight line. This is monotone and anyone can check it with a ruler.</li>
              <li>At or above the 100 anchor, points stay at 100.</li>
              <li>{tailProse(rm)}</li>
            </ul>
            <p>
              The benchmark row matches the archer's age group at that distance: under 18, under 21 or senior, as in
              "Recurve Men(U-21)". Age groups follow World Archery's rule, so an archer shoots under-21 up to and
              including the calendar year of their 20th birthday and moves up on 1 January, not on their birthday.
              An archer who turns 21 in November has therefore been a senior since that January, which is why a card
              can read "age 20" and "Senior" at once. Without a date of birth, the level they entered is read as a
              ceiling: a Sub Junior entry means under-18 and a Junior entry means under-21, while a Senior entry could be
              anyone, so those archers are not rated. If a distance has no row for their age group, the row it does have is used.
            </p>
            <p>
              On the archer page the marks on the bars sit at 50, 75 and 90 points (world #32, #8 and #3). The line beneath the number
              names the band the rating falls in, for example "Between world #8 and #3 level".
            </p>
          </Section>
          <Section id="provisional" target={target} where="Leaderboards, the rating block and Compare">
            <p>
              An archer is <b>ranked</b> once they have {c.min_competitions_ranked} or more competitions in the last {c.rating_years} years.
              With fewer, their rating is still shown but marked <b>provisional</b>, and they are listed below the ranked table
              without a rank. Archers with equal ratings share a rank.
            </p>
          </Section>

          <h2 className="mgroup">Scores</h2>
          <Section id="counted" target={target} where="every score-based number and chart">
            <p>
              A score is one competition's qualification result over a full 720 round ({c.qual_arrows} arrows). When a competition
              shot more than one qualification round, up to {c.averaged_rounds} are averaged into one score, marked "avg of N". The
              qualification rank is shown only when exactly one round counted, because an averaged score has no printed rank.
            </p>
            <ul>
              <li>A round below {c.floor} is left out: it records a retirement or a mishap, not a performance.</li>
              <li>A single-distance round (only one distance shot) is kept on record but never enters a number.</li>
              <li>A blank shows as "—", never 0: 0 would be a score, and a blank is its absence.</li>
            </ul>
          </Section>
          <Section id="best" target={target} where="the archer page tiles and Compare">
            <p>
              <b>Best · 12 months</b> is the highest counted score in the last 365 days. <b>Best ever</b> is the highest on record.
              If two scores are level, the more recent one is shown.
            </p>
          </Section>
          <Section id="recent-average" target={target} where="Compare and the score chart's Form line">
            <p>
              <b>Recent average</b> is the mean of the latest {c.recent_n} counted scores. The <b>Form line</b> on the score chart is
              the same mean, drawn at every round from the {c.recent_n}th on. {recentVersusForm(rm, c.recent_n)} See <See id="rating">Rating · Final Points</See>.
            </p>
          </Section>
          <Section id="trend" target={target} where="the Trend tile and Compare">
            <p>
              On the archer page the <b>Trend tile</b> is year by year. Each calendar year with a counted round has a mean score and
              the number of rounds behind it. The tile shows the latest year's change from the year before it that had rounds, as
              ▲ (up), ▼ (down) or ▬ (level) with the points, and says which two years it compares. Click it to list every year,
              newest first.
            </p>
            <p>
              Every year with a round is listed, however few: a year of one round shows its one round, so a thin year is seen as
              thin and not hidden. If a year in between had no rounds, the change is measured from the last year that did and the
              list says so ("vs 2021 · no rounds in 2022"). The first year has nothing before it, so it has no change.
            </p>
            <p>
              <b>Compare</b>'s <b>Trend (pts/yr)</b> row is a different statistic from the tile: a rate, how fast the scores are moving, in points a year, over the counted scores of the last{" "}
              {c.gap_years} years. It uses the Theil–Sen method: it takes the slope between every pair of rounds and quotes the
              median, so one unusually good or bad round cannot drag it. A rate a year needs {c.min_rounds_trend} rounds spanning{" "}
              {c.min_months_trend} months or more. With fewer, from {c.min_rounds_change} rounds, it shows the change actually seen
              instead: the mean of the last 3 rounds minus the mean of the first 3, with no "/yr". Compare highlights the better
              Trend only between two rates a year.
            </p>
          </Section>
          <Section id="standard-deviation" target={target} where="the Standard Deviation tile and Compare">
            <p>
              Standard Deviation is the spread of the latest {c.consistency_window} counted scores, shown as "± points". It also
              appears as a share of their mean (the coefficient of variation). Smaller means steadier. It needs{" "}
              {c.min_rounds_consistency} rounds, and in Compare the smaller spread is the one highlighted.
            </p>
            <p>
              It is not the rating's <b>Consistency</b>. That is one of the three parts of the <See id="rating">rating</See>, in
              points against the world benchmark, where more is better. This one is a spread in score points, where less is better.
            </p>
          </Section>
          <Section id="arrow-average" target={target} where="the Qual. arrow avg tile, Leaderboards and the Arrow average target">
            <ul>
              <li><b>Qualification</b>: the mean counted score of the last 12 months, divided by {c.qual_arrows} arrows.</li>
              <li>
                <b>Elimination matches</b>: the arrow points shot in matches, divided by the arrows shot. Only matches whose result
                sheet gives arrow points count. Matches decided on set points alone are counted separately and left out. A national
                compound match is {c.compound_match_arrows} arrows.
              </li>
              <li><b>Round robin</b>: worked out the same way from selection-trial round-robin matches.</li>
            </ul>
            <p>The target places each average on a 10-ring face, so the three stages can be compared by eye.</p>
            <p>
              Beside it, for recurve at 70 m and compound at 50 m, are the <b>medallists' arrows at the championship</b>: the
              latest Olympic Games (recurve only; compound joins in 2028) and the latest senior World Championships. Q is their
              ranking-round total over 72 arrows, E all their match arrows over the arrows shot, shoot-offs left out. Hover a row
              to see each medallist's own numbers.
            </p>
          </Section>
          <Section id="score-history" target={target} where="the archer page's Score chart and Compare's Score history">
            <p>
              Each dot is one counted score: filled for national results, a ring for international ones. The solid line is{" "}
              <See id="recent-average">Form line</See>, the mean of the latest {c.recent_n}. The dashed lines are the world qualifying
              scores for the archer's benchmark row: the scores that qualified 1st, 3rd, 8th and 32nd at world events.
            </p>
            {data.anchors.length > 0 && (
              <div className="table-wrap">
                <table className="mini manchors" aria-label="World qualifying scores by benchmark row">
                  <thead><tr><th>Benchmark row</th>{LINE_ORDER.map((l) => <th key={l} className="n">{l}</th>)}</tr></thead>
                  <tbody>
                    {data.anchors.map((a) => (
                      <tr key={a.label}>
                        <td>{a.label}</td>
                        {LINE_ORDER.map((l) => <td key={l} className="n">{fmtScore(a.lines.find((x) => worldLineLabel(x.label) === l)?.score)}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          <Section id="age-curve" target={target} where="the archer page, for recurve at 70 m and compound at 50 m">
            <p>
              How an archer's qualification scores have moved with age, set against the same ages of champions. The champions
              are those of the archer's own age band, and the card says which: <b>Sub Junior (U-18)</b> and <b>Junior (U-21)</b>
              archers are set against the latest World Archery Youth Championships medallists, and <b>Senior</b> archers against the
              latest senior medallists: the Paris 2024 Olympic Games for recurve and, because compound joins the Olympics only in
              2028, the latest senior World Championships for compound.
            </p>
            <p>
              Sub Junior recurve is shot at 60 m, so there are no Sub Junior medallists at 70 m. Where that leaves a band with no
              champions the card says so. Where the publisher has chosen another band's champions in their place, the card names the
              archer's real band, says these are not that band's champions, and says whose they are.
            </p>
            <ul>
              <li>
                Every curve uses full 720 rounds at the Olympic distance (70 m recurve, 50 m compound), at or above the {c.floor}
                floor: an archer's counted rounds, national and international; a medallist's World Archery rounds from 2016 on.
                A 60 m round isn't the same test, so it isn't shown.
              </li>
              <li>
                Scores are averaged per year of age (age at the competition, from the date of birth), and a smooth spline is drawn
                through those yearly points. The faint dots are the archer's single rounds.
              </li>
              <li>A champion's line covers only the ages the archive holds for them: 2016 onwards.</li>
            </ul>
          </Section>

          <h2 className="mgroup">Against the field</h2>
          <Section id="gap-to-leader" target={target} where="the Gap to leader tile, its chart, Leaderboards and Compare">
            <p>
              The same score means different things on a calm day and a windy one. Gap to the leader measures a score against the
              day itself: their score minus the <b>best score of everyone else</b> in the same field, averaged over the same rounds
              as theirs. Above 0 means they led by that many points. Below 0 means they trailed by that many.
            </p>
            <ul>
              <li>The field is every archer with a counted score in that event.</li>
              <li>
                A field needs {c.min_field} or more archers, because leading a handful of archers says little. A competition shot
                over several rounds gets a gap only when every counted round had a field of {c.min_field} or more.
              </li>
              <li>
                The tile is the median gap over the competitions of the last {c.gap_years} years. It needs{" "}
                {c.min_competitions_gap} competitions and says how many of them they led.
              </li>
            </ul>
          </Section>
          <Section id="vs-top-8" target={target} where="the Gap to Top 8 tile, its chart and Compare">
            <p>
              The same idea as <See id="gap-to-leader">Gap to the leader</See>, but measured against the mean of the field's top{" "}
              {c.top_n} scores. One archer's exceptional day moves the leader but barely moves the top-{c.top_n} mean, so this is
              the steadier reference. The same field and window rules apply.
            </p>
          </Section>
          <Section id="leader-lines" target={target} where="the archer page's Score & leader chart">
            <p>
              Two lines through time. One is their score. The other is the best score of everyone else in the same field, which is
              the runner-up whenever they led. The gap between the lines is shaded where they led and where they were behind, and a
              third line shows the field's top-{c.top_n} mean. Competitions with too small a field have no leader line, as in{" "}
              <See id="gap-to-leader">Gap to the leader</See>.
            </p>
          </Section>
          <Section id="tough-day" target={target} where="Competitions, each competition page, and the day chip beside a national result">
            <p>
              A high score on a calm day and a lower one in wind can be the same performance. The leader's score or a field
              average can't show this, because they depend on who entered: a Final NRT full of internationals scores high in any
              weather. So each archer in a field is compared with <b>their own usual level</b>: the median of their other counted
              scores in the same category within {c.usual_window_days} days either side (at least {c.usual_min_others} of them).
              The median, because one bad round would drag a mean down and make every ordinary day look slightly kind.
            </p>
            <ul>
              <li>
                <b>The day's index</b> is the median of those differences across the field. −9 means that, archer for archer, the
                field shot nine points below its usual. An event is measured when {c.day_min_measured} or more of its archers
                have a usual level; a competition's index is the median of its measured events. National competitions only.
              </li>
              <li>
                <b>The words</b> come from where an index falls among all national competitions (or events): <b>Very tough</b> is
                the toughest {c.band_very_tough}%, <b>Tough</b> the rest of the toughest {c.band_tough}%, <b>Typical</b> the middle
                half, <b>Kind</b> up to the kindest {100 - c.band_kind}% and <b>Very kind</b> the kindest {100 - c.band_very_kind}%.
                The scale moves as the archive grows.
              </li>
              <li>
                <b>vs own level</b>, beside a result, is that one score against the archer's usual. Read it against the day: −3 on
                a day the field shot −16 is a strong performance.
              </li>
              <li>
                <b>Weather</b> is the mean over shooting hours (08:00–17:00) at the venue, from Open-Meteo, as in Rita Reporter's
                reports. It is shown as context, never as the proven cause of a score.
              </li>
            </ul>
          </Section>
          <Section id="venues" target={target} where="Competitions › Venues">
            <p>
              Every national venue and how it tends to play. A venue's <b>typical day</b> is the median of its competitions'
              <See id="tough-day"> day indices</See>, labelled on the same scale as a competition; the range is its toughest and
              kindest. Venues are named as the weather lookup places them, so one ground typed several ways ("DDA YAMUNA SPORTS
              COMPLEX, DELHI", "Yamuna Sports Complex, Surajmal Vihar, Delhi") counts as one. Wind, gusts and temperature are
              averaged over its competitions' shooting hours; rain is totalled.
            </p>
            <p>
              <b>Wind and the day</b> sets each competition's mean wind against its day index. r is Pearson's correlation (−1 to
              1; negative means windier days score tougher), and the line is the least-squares fit, read as points on the day per
              extra km/h of wind. A correlation shows the two move together; it doesn't rule out heat, rain or the field's
              mix also playing a part. Most venues have hosted only one or two competitions, so a venue's typical day is an early read.
            </p>
          </Section>
          <Section id="standing" target={target} where="the archer page's Where they stand card">
            <p>
              Where their best score of the season sits in the national field. The archery season runs from 1 April to 31 March.
            </p>
            <ul>
              <li>
                The field is every archer with a counted national score in that category, season and competition filter. Each
                archer is placed by their season's best.
              </li>
              <li>Their rank is 1 plus the number of archers with a higher season best, so tied archers share a rank.</li>
              <li>The chart groups the field in {c.standing_bin}-point bands and highlights the band their best falls in.</li>
            </ul>
            <p>International results have no national field, so they don't appear here.</p>
          </Section>
          <Section id="qualification-finish" target={target} where="the archer page's Qualification → finish card">
            <p>
              Where they qualified (their seed) against where they finished, for every competition that has both. Places gained is
              the qualification rank minus the finish, so a positive number means they finished above their seed. The card counts
              how often they finished better, level or worse, and gives the median move.
            </p>
          </Section>

          <h2 className="mgroup">Matches</h2>
          <Section id="elimination" target={target} where="the Elimination tile, Leaderboards' Win % and Compare">
            <p>
              Elimination matches won and lost. A win percentage is given from {c.min_matches_win_pct} matches; below that only
              the record is shown. Walkovers are not matches and are not counted, and neither are byes. Shoot-offs are counted
              separately, as won out of shot.
            </p>
          </Section>
          <Section id="round-robin" target={target} where="the Round robin tile and Compare">
            <p>
              The round-robin matches of selection trials, won and lost. As with eliminations, a percentage is given from{" "}
              {c.min_matches_win_pct} matches.
            </p>
          </Section>
          <Section id="match-play" target={target} where="the archer page's Match play card">
            <ul>
              <li>
                <b>By round</b>: the record in each round of the draw, from the round of 128 to the final and bronze match. Place
                matches are grouped, and a trial's lower bracket has its own row.
              </li>
              <li>
                <b>Close matches</b>: decided by {c.close_sets} set points or fewer (6–4, 6–5) or by {c.close_points} arrow points
                or fewer (147–144). A match without both scores on record can't be judged close.
              </li>
              <li>
                <b>Met most often</b>: up to {c.top_opponents} opponents they have faced at least twice, most meetings first.
              </li>
            </ul>
          </Section>
          <Section id="head-to-head" target={target} where="Compare">
            <p>
              Compare places two archers side by side in a category they share. The head-to-head record is every match between
              them, national and international, matched by AAI id: a total, then national and international separately, and
              each meeting listed with its competition, round and score. Walkovers are not counted.
            </p>
            <p>
              <b>Selection-trial round-robin matches are not included.</b> The trial result sheets give each archer's
              round-robin wins, losses and scores, but not who they shot against in each match, so a round-robin meeting between
              two archers can't be identified. The head-to-head covers elimination matches only.
            </p>
            <p>
              In the headline numbers the better value is highlighted: higher is better, except Standard Deviation, where the smaller
              spread wins. Competitions is a count, not a merit, so it is never highlighted. Neither side is highlighted when the
              values tie or one of them is blank.
            </p>
          </Section>
          <Section id="abroad" target={target} where="the archer page's Abroad card">
            <p>
              Results at World Archery events: how many events, the median and best qualification rank, the best finish, and the
              record in matches abroad. The table gives the record against each nation met, Indian opponents excluded.
            </p>
          </Section>

          <h2 className="mgroup">Pages, filters and people</h2>
          <Section id="competition-filter" target={target} where="the archer page, Leaderboards and Compare">
            <p>
              Every number except the rating can be narrowed to one type of competition. The filter shows only the types an archer
              actually has.
            </p>
            <ul>
              <li><b>{FILTER_LABELS.all}</b>: everything.</li>
              <li><b>{FILTER_LABELS.national}</b>: {national.map((f) => FILTER_LABELS[f]).join(", ")}.</li>
              <li><b>{FILTER_LABELS.international}</b>: {international.map((f) => FILTER_LABELS[f]).join(", ")}.</li>
            </ul>
          </Section>
          <Section id="leaderboards" target={target} where="Leaderboards">
            <p>
              One board per category, with archers placed by their <See id="rating">rating</See>. A filtered board lists only the
              archers with a counted result of that type in the last {c.rating_years} years. Each column follows the filter except
              the rating and its three parts (Peak, Consistency and Form points, which sit beside it and can be sorted like any
              other column), Rated comps (the rating's own competition count) and Medals (national, all categories). A part the
              rating could not compute shows as a dash. The values are rounded to whole numbers on this page only (a gap of
              2.5 behind the leader shows as −3); the Arrow avg keeps its two decimals and the sort uses the unrounded values.
            </p>
            <p>
              The board never scrolls sideways. As the screen narrows, whole columns drop out, in this order: Medals, Gap to
              leader, Rated comps, Recent avg, Age, Best · 12 mo, Arrow avg and Win %. Rank, Archer, Rating, Peak, Consistency
              and Form always stay. Below about 1040 px the (i) links in the headings go and Consistency is written "Cons.". A
              column that has dropped out is on the archer page; the age filter still works without the Age column.
            </p>
            <p>
              <b>Win %</b> here counts elimination and round-robin matches together, with the minimum of {c.min_matches_win_pct} on
              the combined count. <b>Arrow avg</b> here pools the last 12 months of qualification and round-robin arrows and, for
              compound only, elimination arrows (recurve elimination is set play, so it has no arrow average). The archer page
              keeps its own tiles for each of these, unchanged.
            </p>
            <p>
              The age filter uses each archer's age today: <b>Under 18</b>, <b>Under 21</b> or <b>21 and over</b>. Archers with no
              date of birth on record appear only under All ages. The state filter narrows the board to one state.
            </p>
            <p>
              <b>Rank</b> is the place by rating. Archers on the same rating share a place and the next place is skipped (1, 2, 2,
              4). With the age or state filter on, Rank is counted again from 1 over the archers shown, so the first row is always
              1; with neither it is the board's own rank. The competition filter loads a different board, with its own ranks.
            </p>
          </Section>
          <Section id="national-ranking" target={target} where="AAI Ranking, the archer page's AAI Ranking over time chart and the Squad page">
            <p>
              The Archery Association of India's own rule (indianarchery.org/rules, point 3), applied to the results in this archive
              for the first Monday of every month. For each competition an archer earns the base points of its group, times a share for
              their final position, times a period multiplier. Their total is the best four, and archers level on points share a rank.
            </p>
            <ul>
              <li>
                <b>Base points</b>: 100 for the Senior Nationals and National Games; 80 for senior ranking tournaments (NRTs); 60 for the Junior
                Nationals and Khelo India University Games; 40 for the Sub-Junior Nationals, Khelo India Youth Games and junior NRTs;
                20 for sub-junior NRTs. The finals of the ranking series count as NRTs of their level.
              </li>
              <li>
                <b>Position</b>: 100% for first, then 85, 70, 60, 50, 47.5, 45 and 42.5% down to eighth; 35% for losing in the last 16, 20% in
                the last 32 and 10% in the last 64. Only archers who entered matchplay score.
              </li>
              <li><b>Period</b>: full value for 12 months after the event, 0.75 to 16 months, 0.5 to 20, 0.25 to 24, then nothing.</li>
              <li>All age levels go into one list for each bow and gender, and one archer can score at two levels of the same event.</li>
            </ul>
            <p>
              <b>Why it differs from the AAI's website.</b> The list the AAI publishes counts only events from July 2026 on. "AAI Ranking",
              the default view on the AAI Ranking page, counts the same events; "Last 24 months" applies the rule across the whole archive. It still differs where the AAI lists one archer twice
              with their points split; here they appear once with all of them.
            </p>
            <p>
              <b>What is missing.</b> The archive starts in August 2024, so editions before August 2026 count fewer than 24 months. The
              brackets of the Khelo India University Games of November 2025 and of the sub-junior recurve men at the 4th NRT of March 2025
              aren't in it, so nobody has points from those. At recurve national championships and games the results don't print who finished
              5th to 8th; those four are put in order by set points in the quarter-final, then a shoot-off loss, then qualification, and marked
              estimated. That can move one archer by at most 7.5 points.
            </p>
          </Section>
          <Section id="ages" target={target} where="the archer page and Leaderboards">
            <p>
              Age is completed years today, from the date of birth on the AAI roster, and the Age column and filter on
              Leaderboards use it. The age group is a different thing: World Archery counts it by calendar year,
              not by birthday. <b>Sub Junior</b> (under-18) runs up to and including the year of the 17th birthday,{" "}
              <b>Junior</b> (under-21) up to the year of the 20th, and <b>Senior</b> after that. The group changes on
              1 January, so an archer of 20 can already be a Senior and one of 17 can still be a Junior; the age shown
              is always the true one. With no date of birth the level they entered stands in for the age group, and a
              Senior-level entry gives none, so no rating: see <See id="points">benchmark points</See>.
            </p>
          </Section>
          <Section id="medals" target={target} where="the archer page, Leaderboards and Home">
            <p>
              Medals are read from the bracket: the final gives gold and silver, the bronze match gives bronze. The count is
              national, across all categories. Selection trials award places in the team, not medals.
            </p>
          </Section>
          <Section id="medal-race" target={target} where="Medal race">
            <p>
              Each archer's medal tally, growing one competition at a time from the first on record to the latest. National medals
              come from each event's bracket; international ones are Indian archers' medals at World Archery events. An archer
              counts one medal per event, their best, in individual events only, and only archers with an AAI id are included.
            </p>
            <p>
              Each step is a competition that awarded a medal in the chosen scope and event. Arrows are ordered by total medals,
              then by golds, then silvers; the shaft shows the gold, silver and bronze in it. On the last competition the
              leader's arrow goes into the gold. The race is rebuilt from the archive every time the site is published.
            </p>
          </Section>
          <Section id="player-cards" target={target} where="Funlytics › Player cards">
            <p>
              A card for every rated archer, in their main event: the rated event they shot most recently. The big number is their{" "}
              <See id="rating">rating</See> (rounded down, as game cards show it), with their national rank under the event. The
              card's metal is the world level the rating reaches: gold from 90 (world #3), silver from 75 (#8), bronze from 50
              (#32), iron below.
            </p>
            <p>
              The six stats come from the archer's page, across every competition type: PEK, CON and FRM are the rating's
              Peak, Consistency and Form points; BST their best score of the last 12 months; ARW their qualification arrow
              average over 12 months; WIN the share of elimination matches they won. Cards open with the VBF squad; search to add
              any archer, and each card opens their page.
            </p>
          </Section>
          <Section id="results" target={target} where="the archer page's Results and Matches tables">
            <p>
              <b>Results</b> lists every competition, newest first, as qualification rank → where they finished. "Q6 → Gold" means
              they qualified 6th and won. Its "vs leader" column is that competition's <See id="gap-to-leader">gap to the
              leader</See>. <b>Matches</b> lists every elimination match with the round, the opponent and the score:
              set points for recurve, arrow totals for compound. Byes are not matches.
            </p>
          </Section>
          <Section id="home" target={target} where="Home">
            <ul>
              <li>
                <b>Latest podiums</b> come from the competition most recently added to the archive, taken by the day its result
                document was read, then by competition date.
              </li>
              <li><b>Top rated</b>: the top {c.home_top} ranked archers in each category.</li>
              <li>
                <b>Biggest risers</b>: up to {c.home_risers} ranked archers whose rating Form points most exceed their Consistency points.
                These are archers shooting above their own two-year level right now.
              </li>
            </ul>
          </Section>
          <Section id="squad" target={target} where="Squad, and the VBF mark beside a member anywhere on the site">
            <p>
              The squad is the VBF profile workbook that Rita Reporter uses, matched to results by AAI id. Each member's main category
              is the one they shot most recently, so an archer moving up a distance shows at the new one straight away. Rank is that
              category's leaderboard rank. Members with nothing on record yet are named separately.
            </p>
            <p>
              <b>The squad by event</b> gives each of the six events (recurve men and women at 70 m and 60 m, compound men and
              women) its own board. Every member appears in every event they are rated in, best first; an archer with no rating in an event is left off it. The bar is their
              rating, its colour the world level it reaches: green from 90 (world #3), light green from 75 (#8), amber from 50 (#32)
              and red below. The arrow is their rating's Form points against their Consistency points (left off when either is missing): ▲ means they are shooting above
              their own two-year level right now. The boards are rebuilt whenever new results are published.
            </p>
          </Section>
          <Section id="squad-range" target={target} where="the end of the Squad page">
            <p>
              The squad laid out as a line-up on an archery range, one lane per event. Archery's team events are three archers,
              so each lane fields the three best-rated squad members in that event as its team, the first marked Lead; a lane
              with fewer shows open spots. The team rating is the mean of its three ratings, and the overall squad rating the
              mean of every archer on the line. Anyone not in a team sits in reserve at their main event. An archer can hold a
              place in two lanes, say at 60 m and 70 m, and counts once in the overall.
            </p>
          </Section>
          <Section id="watch" target={target} where="the Squad page, below the squad boards">
            <p>What a coach should look at first, across the squad's six events. It is rebuilt every time new results are published.</p>
            <ul>
              <li><b>▼ Dipping</b>: the rating's Form points {fmtGap(c.watch_dip)} or lower against its Consistency points: shooting
                below their own two-year level right now.</li>
              <li><b>⏸ Absent</b>: no competition of any kind for {c.watch_inactive_days} days or more.</li>
              <li><b>★ Personal best</b>: their best score ever, set in the last {c.watch_pb_days} days, once they have
                {" "}{c.watch_pb_min} or more competitions behind it.</li>
              <li><b>◎ Within reach</b>: a rating up to {c.watch_near} points short of the next world level (50, 75 or 90).</li>
              <li><b>▲ In form</b>: Form points {fmtGap(c.watch_in_form)} or more against their Consistency points.</li>
            </ul>
          </Section>
          <Section id="talent" target={target} where="Talent ID">
            <p>
              Every archer under {c.talent_under} (age today, from the roster's date of birth) with a rating, once for each event they are rated
              in. The rating is already fair across ages: the rating pipeline scores an under-21 archer against the world U21
              benchmarks and an under-18 against U18, so a junior's 75 means world youth #8 level for their age group.
            </p>
            <ul>
              <li><b>World level</b>: a rating of {c.talent_world} or more.</li>
              <li>
                <b>For their age</b>: their best score of the last 12 months, placed among every archer of the same age (whole
                years) with one in the same event: "3rd of 40 aged 16". Needs {c.talent_min_peers} such archers. <b>Top for age</b> is
                the top {c.talent_top_share}% of them.
              </li>
              <li><b>Rising</b>: a <See id="trend">trend</See> of {c.talent_rising} or more points a year. Form is the rating's Form points against its Consistency points.</li>
              <li>The talent map places each archer by age and rating; the world level lines are at 50, 75 and 90.</li>
            </ul>
          </Section>
          <Section id="identity" target={target} where="the archer page and Leaderboards">
            <p>
              An archer in the results who is not on the AAI roster gets a provisional id (PROV-…), so their results still stay
              together. They are marked "not on roster". Without a roster entry there is usually no date of birth, and so no age, which
              is why they appear only under All ages on Leaderboards.
            </p>
          </Section>
        </div>
      </div>
    </>
  );
}
