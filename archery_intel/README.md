# India's Archery Intelligence System

```bash
.venv/Scripts/python.exe -m archery_intel
```

Then open <http://127.0.0.1:8000>. Nothing else is needed: no build step, no
node, no separate database. It reads the Postgres archive this project already
maintains and serves an interface over it.

It is a **reading** system. It never writes to the archive, never re-extracts a
document and never alters a verified result. Ingestion belongs to National Hero
and International Superstar; reporting belongs to Rita Reporter; this answers
questions.

---

## What it is for

One question, asked many ways:

> What does this data tell us about an archer's current level and future
> potential?

The five it decomposes into are the five the navigation follows — who is good,
who is improving, who has potential, how close are we to world level, and why
did something happen.

---

## The three decisions that shape everything

**Scores are only comparable within a category.** The key is
`(bow_style, gender, distance_m)` — a 70m recurve total and a 50m compound
total measure different events, and an average across them describes nobody.
Every percentile, benchmark and peer comparison is taken inside one category.
An archer who shoots two categories has two profiles, and the interface shows
both rather than merging them.

**A benchmark is the world top 10%, not the world median.** Half the
international field sits below its own median by construction; measured that
way, 555 Indian archers in this archive were "international ready", which is a
broken threshold rather than a finding. At the 90th percentile the figure is
about thirty, which is a cohort a federation can act on.

**Sample size travels with every number.** A win rate arrives with its match
count, a trend with its rounds and its span, a classification with its
evidence level. Where the archive cannot answer, the field is null and the
interface shows an em dash — never a zero, because a coach reading a zero will
believe it.

---

## The athlete model

`analytics/metrics.py`. Per archer, per category:

| Group | What it holds |
| --- | --- |
| **Level** | best, best-4, recent-4, season and career means, and a *shrunk* estimate |
| **Form** | recent-4 against best-4, momentum, days since last shot |
| **Development** | robust slope per year, r², observed change, 12- and 24-month change |
| **Consistency** | SD, coefficient of variation, IQR, and a 0-100 index |
| **Match play** | record, win rate, close matches, shoot-offs, medals, seed-to-finish |

Two of these deserve their reasoning stated, because both were wrong first.

**Shrinkage.** The headline standard is the recent-4 pulled toward the category
mean, weighted by *how many rounds the archer has shot in total*. Weighting it
on the recent-4 window instead — which is four rounds for everybody — gave
every archer the same half-and-half pull and dragged a 34-round archer fourteen
points. One good day must not outrank a career, but a career must not be
dragged by the prior either.

**The development trend is Theil–Sen, and only over a full year.** A young
archer's first recorded competition is often far below everything that
follows, and least squares pivots on exactly that point — the most influential
round in the fit and the least representative. The median pairwise slope is
unmoved by it. And a rate is only quoted where there are six rounds spanning
twelve months: annualising eight months of genuine improvement produced
"+260 points a year", which no archer has done on a 720 round. Below that
threshold the *observed* change is still shown, because it happened.

---

## The talent index

`analytics/talent.py`. A weighted composite, never a prediction:

| Component | Weight | Why |
| --- | --- | --- |
| Age-adjusted standard | 26% | the only axis that separates a good archer from a young archer who will become one |
| Development rate | 22% | trajectory at seventeen says more than a total at seventeen |
| Current standard | 18% | deliberately not dominant — ranking by it reproduces the national ranking |
| International proximity | 14% | distance to the world top 10% |
| Consistency | 8% | repeatability |
| Match play | 7% | does qualification transfer to the bracket |
| International exposure | 5% | evidence beyond the domestic circuit |

Every component is reported with its score, its weight and the sentence behind
it. A component that cannot be computed has its weight **redistributed**, not
scored zero — an archer who has never shot abroad is unmeasured on exposure,
not bad at it.

There is no "probability of becoming an Olympian". No archer in this corpus has
been followed from junior to elite inside the data, so no such model can be
validated, and a number presented that way would be invention dressed as
analysis.

---

## The elite pathway

Where Olympic medalists were at each age, with an Indian archer drawn on top.
`/api/pathway/olympic`, and the **Elite Pathway** page.

**It needed data the results feed does not carry.** World Archery publishes no
age with a result. It does publish a date of birth, on a different content type
- `ATHLETEBIOGRAPHY`, one athlete per request - and `fetch_athlete_birthdays.py`
harvests it:

```bash
.venv/Scripts/python.exe fetch_athlete_birthdays.py --olympians --linked
```

That is 502 archers: the 297 who shot at Rio, Tokyo or Paris, plus everyone
linked to the Indian roster. All 502 returned a date. There is no bulk
endpoint, so the cohort is chosen rather than exhaustive; `--all` exists and is
an hour of requests.

The chart draws each medalist's whole career as a faint line, their 10th-to-90th
percentile band at each age, and the selected archer in accent over the top.
Below it, where the archer's latest round falls against the medalist median at
that same age.

**It is a developmental comparison and says so on the page.** Matching the band
at seventeen does not make an Olympian and sitting below it does not rule one
out. No archer in this corpus has been followed from junior to medal inside the
data, so nothing here is a forecast.

A second benefit came free: the international age percentile in the talent index
used to be computed from the only internationals with a birthday - Indian
archers abroad - so it compared India with India. It now uses real international
age bands.

## Archery AI

`/api/ask`. A question becomes a **structured query over the loaded archive**,
which is run, and then described. It is not a language model asked to recall
facts: the numbers come from the same code paths that fill every other page, so
an answer here and a figure on the athlete page cannot disagree.

What the parser understood is returned with the answer, so a question read the
wrong way is visible rather than silently answered.

---

## Performance

The whole corpus — 15,834 qualification rounds, 17,838 matches, 4,226 placings
— is read in a handful of queries at start-up (about three seconds) and held in
memory. Every page then answers from a list comprehension. At this size there
is no reason to pay for a query per athlete per page, which is what makes
analytics dashboards slow.

After an ingestion run, `POST /api/admin/reload` re-reads it without a restart.

---

## Layout

```
archery_intel/
  __main__.py            the local server
  api.py                 JSON endpoints and Archery AI
  data.py                loads the archive into memory, builds the fields
  analytics/
    metrics.py           the athlete model
    talent.py            the index and the classifications
  web/                   the interface - one page, no build step
```

Tests are in `tests/test_archery_intel.py`. They pin the judgements rather than
the arithmetic: the shrinkage, the twelve-month floor, the world top-10% bar,
and the rule that nothing is invented.
