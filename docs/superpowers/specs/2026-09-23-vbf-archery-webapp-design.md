# VBF Archery: the staff webapp, and what it shows

**Status:** design approved section by section on 2026-09-23. This document is
waiting for review.
**Part 1 of 3.** This spec settles *what the site shows, who can get in, and how
it looks*. Part 2 is how it is built and hosted: framework, API, deployment,
email delivery. It is a separate design. Part 3 builds both.

## Purpose

A web application where VBF staff can look up any Indian archer and see every
result, the analysis behind it, and how it compares with the world. It is built
the way a sports data scientist would build it: every number states how many
results it rests on, nothing is invented where the archive is silent, and each
method is published on the site.

## Scope

**In scope:** Indian archers who have at least one result in the archive, their
national results, their international results, and the world data used as a
yardstick (benchmarks, world medalists, world rankings).

**Out of scope, by decision:**

- **Foreign archers have no pages.** They appear only as opponents, in
  benchmarks, and in world-ranking and world-event context.
- **Roster-only archers have no pages.** That is about 10,000 registered
  athletes with no result on record, including all of Indian Round and Para,
  which the archive holds no results for.
- **Any write action.** The site only reads. "Flag a problem" was proposed and
  turned down.
- **Archery AI** (the prototype's question box).
- **Photos.** The roster's `profile_image` holds AAI-portal filenames, some of
  them PDFs, and not image files.
- **Languages other than English.**

## Access: VBF staff only

The site is closed to the public. This replaces the first decision in the
brainstorm, which was a public site.

1. **Sign-in page.** It asks for an email address. Only addresses whose domain
   is exactly `vijayibharat.org` are accepted, compared case-insensitively on
   the server. `x@vijayibharat.org.evil.com` and `x@notvijayibharat.org` are
   refused.
2. **One-time code.** A 6-digit code is emailed to the address. It is valid for
   10 minutes and works once. Five wrong entries void it. Sending is
   rate-limited to one code a minute and five an hour per address. The server
   stores codes hashed and never in plain text.
3. **Session.** Entering the code opens a session that lasts **30 days from
   sign-in, fixed**. It was 8 hours until changed later on 2026-09-23.
   Activity does not extend it. **There is no sign-out button.** When the
   session expires, the next request lands on the sign-in page.
4. **Revoking one person.** Because the domain check happens only at sign-in,
   the operator can end one person's sessions and block their address with a
   single command (for example when someone leaves VBF). Everyone else stays
   signed in.
5. **Every data request is checked**, not only page loads. Without a valid
   session the API returns nothing.
6. **Sign-ins are logged**: the address, the time, and whether it succeeded.
7. **Sending uses the project's Gmail integration** (`integrations/gmail.py`),
   whose token can send and nothing else, from the operator's own account.
8. **Sign-in data lives in its own database schema.** A cloud rebuild runs
   `drop schema public cascade`, and sessions must survive it.

Part 2 gives the mechanics.

## What the archive holds (measured 2026-09-23)

| | |
| --- | --- |
| National competitions | 42, Aug 2024 to Aug 2026: NRT 18, Selection Trial 11, National Championship 6, Final Women NRT 2, Final NRT 2, Khelo India 2, National Games 1 |
| National events | 290 |
| Archers with a result | 2,454, of whom 760 are under 18 and about 138 have no birth date |
| Qualification rounds | 15,694 (15,610 with a total) |
| Elimination matches | 7,869 |
| Round-robin matches | 6,448 |
| Final placings | 3,420 |
| World competitions | 218, Aug 2016 to Jul 2026 |
| World archers | 8,375, of whom 8,330 have a birth date and 255 are Indian (210 linked to the national roster) |
| World-ranking lists | one issue, 14 Sep 2026 |

**The median archer has 3 rounds on record, and only 778 have 6 or more.**
That thinness is why sample sizes appear on every page.

## Site map

Sign-in · Home · Archer · Leaderboards · Competitions · India vs the World ·
States · Compare · Analytics · Talent ID · Squad · Method.

The site is built around archers: search and the archer page are the centre,
and the other pages are ways to reach an archer.

### The competition-type filter

One filter covers every national type (NRT, Selection Trial, National
Championship, Final NRT, Khelo India, National Games), plus international
events grouped by level (Olympics, World Championships, World Cup, continental,
other). It appears on the archer page, the leaderboards and the Analytics page.
The default is **All**. Every statistic, chart and table recalculates for the
chosen types, and the sample counts change with them. **The rating is the one
number that ignores the filter**, and the page says so beside it.

## Pages

### Home

- Archer search, by name or AAI id.
- Podiums from the most recently ingested competition, by category.
- Top-rated archers in each of the six categories.
- **Biggest risers:** ranked archers whose Form points exceed their Average
  points by the most.

### Archer

One page per archer, with a tab for each category they shoot
(bow × gender × distance).

**Header:** name, AAI id, state association, date of birth and age, current age
category, bow, current world rank where they have one, national medal count,
and when they last competed. A **VBF** badge for squad members, and a "not on
the AAI roster" badge for provisional (`PROV-`) ids.

**Headline numbers.** Each shows the count behind it, and shows "—" below its
minimum:

| Number | Rule |
| --- | --- |
| Rating | Final Points, see *The rating*. Marked provisional below 3 competitions |
| Potential / Average / Form | The three parts of the rating, in points |
| Best score | The last 12 months, and all-time |
| Recent average | The latest 4 rounds |
| Trend | Points per year, Theil–Sen, over the last 2 years (the rating's window). Shown only with 6+ rounds spanning 12+ months; otherwise the change actually observed |
| Consistency | The spread (standard deviation) of the latest 12 scores, and that as a share of their mean. 4+ rounds |
| Gap to leader | The median of their competition gaps to the leader over the 2-year window, with "led N of M". Minimum 3 competitions. See *Gap to the leader* |
| vs top 8 | The median of their competition gaps to the top-8 average over the same window. Minimum 3 competitions |

**Match play:**

| Number | Rule |
| --- | --- |
| Elimination win % | Matches actually shot. Byes and walkovers are excluded, including compound byes stored with the absent archer on 0. Minimum 6 matches |
| Round-robin win % | Selection trials |
| Arrow average: qualification, elimination, round robin | Shown side by side. Shoot-off arrows, byes and walkovers are excluded |
| Shoot-off record | Won and lost |
| Win % by round | Every bracket round they shot, from the Round of 128 to the Final, with the bronze match, place matches and a trial's lower bracket as their own rows |

Arrow averages come from:

| | National | International |
| --- | --- | --- |
| Qualification | total ÷ 72, both bows | both bows |
| Elimination | **compound only**: match total ÷ 15. Recurve shows "—" because the brackets hold set points only | both bows, from the arrow-by-arrow table |
| Round robin | both bows, as printed per match | — |

**Charts:**

1. **Score history.** Every 720 round over time, national and international
   marked differently, with a Form line (the mean of the latest 4) and the world
   #1/#3/#8/#32 qualifying scores as flat reference lines. A **Score | Score &
   leader | Gap to leader | vs top 8** switch redraws the same competitions:
   - **Score & leader** draws their score line against the leader's line, the
     best score of everyone else in the field (the runner-up when they led, so
     a win shows as a margin above it), with the field's top-8 average as a
     faint dashed line and the space between their line and the leader's
     shaded in their colour where they led and the leader's where they
     trailed, the lines averaged over rounds like the score;
   - in the two gap views the zero line is the reference (the leader, or the
     top-8 average), a point above it means ahead, and a dashed line marks the
     2-year median when there are 3 or more competitions.
2. **Where they stand.** Their position in the national field in their latest
   season for the category: their season's best against every archer's season
   best (the season runs 1 April to 31 March), drawn as the field's histogram
   with their band marked, and a line per season of rank and field size.
   National filters only.
3. **Qualification → finish.** For each competition, the rank they qualified at
   joined to where they finished.
4. **Match play.** Wins and losses by round, close matches (within two set
   points, or three arrow points in compound), shoot-offs, and the opponents
   they have met most often (twice or more).
5. **Abroad.** World events, qualifying ranks, best finishes, and their record
   against each nation.
6. **Pathway.** Their scores by age drawn over the world medalists' band at
   each age, labelled as a developmental comparison and never a forecast.
7. **Talent index.** Each component with its score, its weight and the reason
   behind it.

**Tables:** every result (competition, date, age on the day, score, gap to the
leader, qualifying rank, final place, medal, source document and page) and every
match, with each opponent linked.

Single-distance rounds, such as Bokaro 2026's weather-shortened 70 m, appear in
the results table marked as such, and never in a chart or a number.

### Leaderboards

One table per category:

| Category | Archers (2 yrs, ≥400) | Ranked (3+ competitions) |
| --- | --- | --- |
| Recurve Men 70 m | 545 | 258 |
| Recurve Women 70 m | 363 | 198 |
| Recurve Men 60 m | 309 | 96 |
| Recurve Women 60 m | 269 | 101 |
| Compound Men 50 m | 663 | 329 |
| Compound Women 50 m | 507 | 263 |

*Counts are from national results as of 2026-09-23. International results add
to them.*

- **Columns:** rank, archer, state, age, rating, best score (12 months), recent
  average, competitions, medals, elimination win %, qualification arrow
  average, median gap to leader. Any column can be used to sort.
- **Filters:** age (under 18, under 21, all, using the birth date; archers
  without one appear only under All), state, competition type.
- **Ranked rows need 3 or more competitions** in the rating window. Everyone
  else is listed underneath as **provisional**, without a rank.
- **Labelled as the VBF rating**, not the AAI ranking.

### Competitions

A list of competitions filterable by type and season. Each competition opens to
its events, and each event shows:

- the qualification table: the printed rank, with a rank the site calculated
  marked as calculated;
- the bracket;
- the podium;
- for selection trials, the round robin, its standings, and the combined
  standing that is the trial's final rank.

### India vs the World

- **Benchmarks against India's best**, per category: the world #1/#3/#8/#32
  scores next to India's top rated archers.
- **"India at <event>"** pages, one for each world competition with Indian
  entrants: qualifying ranks, finishes and matches.
- **Indians' current world ranks** from the latest World Witcher issue. Rank
  movement is added once a second issue exists.

### States

A table of the 36 state associations: archers with results, ranked archers,
national medals, and top-rated archers per category. Each state has a page
listing its archers, its medal history and its depth per category.

### Compare

Two archers in the same category side by side: headline numbers, both score
histories on one chart, and their head-to-head record, national and
international.

### Analytics

**Rules for every chart:**

- category and competition-type filters;
- **highlight an archer or the VBF squad**, whose points stand out over the
  field;
- a line or cell is drawn only with **5 or more archers**, or **10 or more**
  for a percentage, and every chart states its counts;
- **India and World always use the same two colours**;
- each section opens with its key figures, computed from the data and never
  typed by hand.

| # | Chart | Construction |
| --- | --- | --- |
| 1 | **Age vs score** | One chart per distance, since under-18 recurve archers shoot 60 m. Dots: each Indian archer's score at each competition, at their age that day. India's median and 10–90% band by age. **World medalists' median** by age, drawn from age 17: individual medalists at the Olympics and the senior World Championships, 2016–2026. Below 17 there are too few (recurve 2 at 15, 3 at 16), so the line comes from **the top 8 at the World Archery Youth Championships** (U18 at 60 m, U21 at 70 m). World #1/#3/#8/#32 qualifying scores as flat lines. |
| 2 | **Improvement by age** | Pairs of an archer's competitions 9–15 months apart. The change in score, plotted at the earlier age: median and interquartile band, India against the world. At least 10 pairs per age. |
| 3 | **Depth against world standards** | Per category and season, the number of Indian archers whose best score reached the world #32, #8, #3 and #1 qualifying scores. National data covers two seasons; results abroad go back to 2016. |
| 4 | **Qualification advantage → win probability** | The higher qualifier's winning chance against the gap between the two archers' qualification scores in the same event. Four lines: national and world, recurve and compound. |
| 5 | **What it takes to win** | Compound: winning chance against the archer's own match total, marking the totals that win 50% and 80% of the time, by round. Recurve: how often each set result occurs (6-0 … 6-5) and the shoot-off rate. National beside world. |
| 6 | **India abroad** | Indian win % at world events by round, and a table of wins and losses against each nation. |
| 7 | **Seed to finish** | The four views of the *Where Medallists Qualify* artifact (claude.ai/artifact/UairhwYN7s1HFeC6Tjv2cf): medalists' qualifying bands, the medal rate for each qualifying rank, one dot per medalist, and the podium standard. It now shows **national beside world**. Formats are compared only with like: National Championships alongside World Championships and World Cups; NRTs in their own row, because only their top 16 enter the bracket; **selection trials and Final NRTs excluded**. |
| 8 | **Podium standard** | Medalists' qualification scores per category, national against world, with the benchmark scores marked. |
| 9 | **Age of medalists** | The age spread of national medalists against Olympic, World Championship and World Cup medalists, per category. |
| 10 | **Leading score by competition** | Per category, each competition's leading qualification score over time, with the category's interquartile band shaded, so low-scoring days stand out. Labelled "low-scoring event", never "windy": the archive holds no weather, and a weak field also lowers the leading score. |

A first pass on chart 7 (2026-09-23): NRT medalists qualified in the top 8 80%
of the time, median 4th. National Championship medalists: 68%, median 5th, and
14 of 71 from 17th or lower. The #1 qualifier medals in 102 of 198 national
events and wins gold in 54, against the world's 47% and 23%. **One NRT medal
comes from a qualifier ranked 17th or lower, which the format rules out.** The
build checks it against the source PDF.

### Talent ID

For each category, archers ranked by the talent index, with an age filter. The
index is the prototype's (`archery_intel/analytics/talent.py`), unchanged:
age-adjusted standard 26%, development rate 22%, current standard 18%,
international proximity 14%, consistency 8%, match play 7%, international
exposure 5%. Every component shows its score, its weight and the sentence
behind it. A component that cannot be measured has its weight redistributed
rather than scored zero. The page states it is a composite, not a prediction.

### Squad

VBF squad members, taken from the same VBF profile workbook as Rita Reporter
(`rita_reporter.selection.vbf_roster`) and matched on AAI id, so the site and
the squad reports always agree. For each member: rating, form, last
competition, and a link to their page. The squad's latest competition results
are shown together. Squad members carry the VBF badge everywhere.

### Method

In order:

1. **What's in the archive:** a live coverage table.
2. **The rules** (next section).
3. **The rating:** Final Points in full, each category's anchors, and a small
   chart that turns a score into points.
4. **The talent index:** components, weights, the redistribution rule, "not a
   prediction".
5. **Known gaps**, with live counts.
6. **Data quality:** open `data_quality_issues` by severity, today 1 error and
   84 warnings.
7. **Glossary:** arrow average, Potential, Form, Average, seed, bye, walkover,
   shoot-off, provisional.

## The rating

**Final Points, exactly as the performance workbooks compute it.** Staff see
the same number on the site and in the workbook.

- **Potential**: the mean of the best 4 scores. **Average**: the mean of all.
  **Form**: the mean of the latest 4 by date. Each uses every score available
  when there are fewer than 4.
- Each is converted to points against its own anchors (`benchmark_anchors`,
  measures P, A, F): the scores that qualified 1st, 3rd, 8th and 32nd at world
  events are worth 100, 90, 75 and 50. The conversion is piecewise-linear and
  capped at 100, with a straight line to zero below the 50 anchor
  (`analysis/scoring.py`).
- **Final Points** is the equal-weight mean of the three.
- **Window:** the last 2 years, national and international together.
  Multi-round competitions average rounds 1–3 into one score. Scores under 400
  are excluded, and so are single-distance rounds.
- **Ranked from 3 competitions.** Below that the archer is provisional. The
  formula stays identical to the workbooks, so the minimum is enforced by this
  cut rather than by adjusting the rating.

Checked on a real archer: Bommadevara Dhiraj, Recurve Men, 23 competitions in
the window. Potential 691.0 → 88.7, Average 678.3 → 80.5, Form 683.2 → 93.8,
**Final Points 87.7**.

## Data rules

| Rule | Detail |
| --- | --- |
| Compare like with like | Scores are compared only within bow × gender × distance |
| Which rounds count | 720 rounds only. Under 400 is treated as a retirement and excluded, and each exclusion is listed. Single-distance rounds appear in tables, never in numbers (`total` is NULL) |
| Multi-round competitions | Rounds 1–3 are averaged into one score per competition |
| Window | The rating and leaderboards use 2 years. History shows everything. **Benchmarks are not windowed**, by decision |
| Ranks | `printed_rank` wins. A calculated rank is marked as calculated |
| Placings | Medals come from the bracket (`derive_medals.py`). A selection trial's final rank is its combined standing |
| Byes and walkovers | Never counted as matches in win % or arrow averages |
| Identity | 19 provisional ids carry a "not on the AAI roster" badge |
| Minimum samples | Rating 3 competitions · consistency 4 rounds · trend 6 rounds over 12 months · win % 6 matches · chart cells 5 archers, or 10 for a percentage. Below the minimum the site shows "—", never 0 |
| Reference lines | World #1/#3/#8/#32 lines use the Average (A) anchors, the mean score that qualified at that position |
| Freshness | The footer shows "National results as of <date>; world results as of <date>", the newest **`extracted_at`**, never `loaded_at`, which a refresh rewrites for every document |
| Sources | Every result and match names its source document and page |
| Gap to the leader | See *Gap to the leader* below |

## Gap to the leader

Conditions move every score: across national events the leading Recurve Men
70 m score runs from 655 to 695, and Recurve Women 70 m from 621 to 686. The
leader tracks the field (correlation with the top-8 mean 0.79–0.95 by category),
so a score read against the leader on the same day is far less exposed to
conditions than the raw score. It is a descriptive analytic and **never enters
the rating**.

- **The field** is everyone with a counting score (400 or over, not
  single-distance) in the same event (bow × gender × age level × distance) and
  the same round. A field under 8 archers gives no gap. A multi-round
  competition has a gap only when every counted round's field has 8 or more,
  so the score and the gap always average the same rounds.
- **Gap to the leader** = the archer's score minus the best score among the
  *other* archers in that field. Negative is behind (−9), 0 is a tie for the
  top, positive is the margin by which they led (+4 over 2nd).
- **vs top 8** = the archer's score minus the mean of the field's top 8 scores
  (the archer included when they are in it). It is steadier than the leader gap
  when one archer runs away with qualification (the leader's margin over 2nd is
  usually 3 points, but has reached 32).
- **Multi-round competitions** average the per-round gaps of rounds 1–3 into one
  gap per competition, as scores are averaged.
- **International** gaps are taken against the full world field, which the
  archive holds, so they measure the distance to world-class leaders; the
  competition-type filter keeps them apart from national gaps.
- **"Led"** means a competition gap of 0 or more.
- Shown as a whole number when it is one, otherwise to one decimal (a top-8
  gap is usually fractional even for a single round).

## Known gaps, shown where they matter

Each appears as a note on the tile or chart it affects, with a live count, as
well as on the Method page:

- national recurve eliminations have no arrow average, because only set points
  were extracted;
- some events are missing placings at positions 4–16;
- about 138 archers with results have no birth date and are left out of the age
  charts;
- one world-ranking issue exists so far;
- the archive has no Indian Round or Para results.

## Visual design

Two themes, one layout. A switch in the top bar changes between them.

| | Night mode: **A · Night Range** | Light mode: **B · Broadcast** |
| --- | --- | --- |
| Feel | A stadium scoreboard at night | World Archery's TV graphics |
| Background | Near-black `#070B14` | Royal-blue gradient `#041532 → #0F57C6` with fine diagonal lines, and white panels |
| Accent | Target gold `#FFC400`, the only accent | Gold `#FFD200` tabs; data in blue `#0B5ED7` |
| Type | Barlow Condensed, italic for display and numbers; Inter for text | Saira Condensed for display and numbers; Titillium Web for text |
| Shapes | Rounded cards with a gold top rule; faint target rings behind the hero | Cut-corner panels; the archer's name in a TV-style name strap with a gold tab |

- **The default follows the device's light or dark setting.** The switch
  overrides it, and the browser remembers the choice.
- **Archery motifs:** the target-face logo mark, target rings in the hero, and
  arrow averages placed on a target face.
- **Ring colours are decoration and literal ring values only.** They are never
  used as chart series colours, where red would read as "bad".
- **The top bar shows the date the session ends** ("Session ends 23 Oct"),
  because there is no sign-out button.
- The mockups are in
  [2026-09-23-vbf-archery-webapp-mockups.html](2026-09-23-vbf-archery-webapp-mockups.html)
  and are the reference for both themes. Open the file in a browser to see all
  three directions; A and B were chosen.

## How it is built

See [Part 2](2026-09-23-vbf-archery-webapp-build-design.md). Python computes
every number after each ingest and publishes finished page documents. Data Singh
mirrors them to Neon. Netlify functions serve them to a React app behind the
sign-in.

## Decisions (2026-09-23, operator)

| Decision | Choice |
| --- | --- |
| Audience | VBF staff only, with sign-in by `@vijayibharat.org` email code (replaced "public, no login") |
| Session | 30 days fixed (changed from 8 hours), no sign-out button, per-person revocation |
| Rankings | Leaderboards plus a published rating |
| Rating | Final Points, unchanged, ranked from 3 competitions |
| World scope | Indian archers only; the world as yardstick |
| Language | English only |
| Site shape | Built around archers |
| Analytics | The ten charts above, including *Where Medallists Qualify* extended to national data |
| Restored for staff | Talent index, pathway chart, birth date and age, VBF squad view |
| Additions | Match win %, arrow averages by stage, competition-type filter |
| Not built | Flag a problem, Archery AI, photos |
| Style | A (Night Range) as night mode, B (Broadcast) as light mode |
| Gap to the leader (2026-09-25) | Added: gap to the leader and vs top 8 on the archer page (tiles, a chart switch, a results column), a leaderboard column, and Analytics chart 10. Descriptive only; the rating is unchanged; a Score & leader line view (the best score of everyone else, the runner-up when they led), with a gap only when every counted round's field has 8 or more |
