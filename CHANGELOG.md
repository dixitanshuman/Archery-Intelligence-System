# Changelog and Roadmap

**What is built, what it does today, and what comes next.**

This document distinguishes **implemented and verified** capability from **planned**
ideas. Everything under [Implemented](#implemented) exists in the codebase and is
covered by tests or a validator. Everything under [Roadmap](#roadmap) does not.

---

## Current state at a glance

| | |
| --- | --- |
| **Status** | All phases implemented, validated and in use |
| **Python** | 3.12.7 |
| **Tests** | 247, all passing, ~5 s, no network required |
| **Validators** | 3 independent, all checks passing |
| **Source documents processed** | 43 |
| **Athletes rated** | 2,668 across three workbooks |
| **Last verified** | 2026-08-06 |

---

## Implemented

### Phase 0 — Data acquisition

#### Document extraction framework

| Capability | Detail |
| --- | --- |
| PDF loading | pdfplumber with word-level geometry |
| OCR fallback | pypdfium2 + RapidOCR, triggered when a document has no usable text layer |
| Header parsing | Competition name, venue and date, anchored on the first date |
| Heading interpretation | Bow style, gender and age category from section headings |
| Geometry-aware parsing | Words clustered into visual lines and columns |
| Score-group detection | Found by arithmetic, confirmed by column position, multiple strides tried |
| Multi-round support | Round 1/2/3 each become their own row |
| Reprint de-duplication | Duplicated page blocks recognised by content |
| Clarification workflow | Ambiguous headings stop and ask; answers persist |
| Content-hash ledger | A document is never processed twice, whatever it is renamed to |
| Per-document workbooks | `Records`, `Document`, `Provenance`, `Issues` sheets |
| Master workbook | Appended behind a cross-process file lock |
| Out-of-scope skipping | Team, mixed team, Indian Round, Barebow, absent archers |

**Deliberate scope limits:** para-archery documents are kept in `Results/Para/` and not
processed.

#### Elimination (match-play) extraction

Read from the same documents, in the same run, and written to their own master
workbook. A document is complete only when both halves of it have been read.

| Capability | Detail |
| --- | --- |
| Dynamic page discovery | A page is a bracket because it carries a round header and archer rows, never because of its page number |
| Column recovery | Round labels are printed over their columns, so a label inside a fragment's span places it in that round |
| Round vocabulary | `1/48`…`1/4`, Quarter/Semi/Final, Gold and Bronze medal matches, in every spelling the corpus uses, with a progression order |
| Match reconstruction | Archers paired within a column, match or target numbers matched to the pairing |
| Winner determination | The name reprinted in the next column first, then a shoot-off star, then a walkover, then the scores — and any disagreement between them is reported |
| Recurve set points | Set-point totals with shoot-off arrows, in both the `5,9*` and `5(9)*` notations |
| Compound cumulative | Totals out of 150 with shoot-off arrows, star-marked winners |
| Byes and walkovers | Recognised and labelled; the opponent advances, the score stays empty rather than becoming zero |
| Classification bracket | `Loser of M#n` entrants recognised; the `Round` column then names the places the match decided — `3rd-4th`, `5th-6th`, `7th-8th` … `15th-16th` — and reads `Lower bracket` for a round that settled no pair of places |
| Only contested matches written | A bye has nobody in it and a walkover was conceded by an archer marked DNS. Both are counted and reported, never written as a result |
| Arithmetic count check | Matches per category checked against the number of archers: `A-1` for a straight knockout, `A÷2 × rounds` for a full placement draw, and an archer in more matches than the draw has rounds is reported |
| Seeds | Read from the round that states them and carried to every later appearance of that archer |
| AAI ids | Three layers, narrowest field first: the document's qualification table for that category, then every id printed anywhere else in the same PDF, then `player_profile_master.xlsx` narrowed to the bracket's bow style and gender. Same name rules the rating engine uses, never guessed when two archers share a name. 99% identified on a document with a qualification table, 82% on one that is brackets from cover to cover |
| Final placings | The ranking column, with medals derived from position |
| De-duplication | A sheet reprints the column that fed it; the same match is recorded once |
| Wrapped names | A name split over three lines is read whole, with its unit kept separate |
| Source defects | `#REF!`, doubled labels, `byeee` and the like are recorded, not silently dropped |
| Page questions | A column whose archers cannot be paired stops the document with a question naming the file and page, plus a PNG of that page |
| Round from the numbering | A national ranking tournament numbers its matches straight through the draw, so M#25 is the final, M#26 the 3rd-4th and M#27 the 5th-6th — recognised from the structure, which is what stops one "Finals" column reading as four finals |
| Competition register | `Master_Competitions.xlsx`: one row per competition with its type (NRT, Final NRT, National Championship, Selection Trial, National Games…), categories, draw sizes and extraction counts |
| Top-up mode | A document already extracted for qualification is re-opened for brackets alone, so its qualification rows are not written twice |

**Deliberate scope limits:** Recurve and Compound individual events only, matching
qualification. Indian Round, team and mixed-team brackets are counted and named in
the Issues sheet, never silently dropped.

**Not in the source documents:** no competition in this corpus prints set-by-set or
end-by-end arrow scores; brackets carry match totals only. The `Set Scores` column
exists and stays empty, so a document that does print them needs no schema change.

#### World Archery scraper

| Capability | Detail |
| --- | --- |
| JSON API client | Rate-limited, retrying, with a per-call timeout override |
| Competition discovery | Date-window walk, or whole-archive fetch |
| Category mapping | 12 in-scope codes → event, level, gender, distance |
| Indian athlete filter | NOC = `IND` |
| Half-score retrieval | Per-distance scores, never invented when unpublished |
| Resume | Competition ids already in the workbook are skipped |
| Empty-competition markers | Recorded so they are not re-fetched |

### Phase 1 — Benchmark generation

| Capability | Detail |
| --- | --- |
| Tag-based competition selection | Matches World Archery's own `SubLevel`, not competition names |
| Four sources | Olympics ×3, World Championships ×5, World Cup Stages ×12, Youth Championships ×5 |
| 720-round validation | From the leader's scorecard: 72 arrows, no face above 10 |
| Fallback validation | Standings header and score range when no scorecard exists |
| Per-category validity | A competition can be valid for recurve and invalid for compound |
| Quota preservation | A rejected competition does not consume the quota |
| Rank extraction | Ranks 1, 2, 3, 32 only; zero scores treated as withdrawals |
| Three measures | Potential (best 4), Average (all), Form (latest 4 by date) |
| Short-sample flagging | Recorded rather than padded |
| Template fidelity | `Sheet1` matches `Benchmarks.xlsx` row for row, asserted by a test |
| Audit trail | `Competition Selection` sheet records every take and skip with a reason |
| Offline rebuild | `--from-cache` regenerates with no network |

**Verified rejections** — both confirmed against the live website:

| Competition | Reason |
| --- | --- |
| Antalya 2025 World Cup stage 3 | 11-point inner ring; rank 1 shot 589 |
| Madrid 2026 World Cup stage 4 (compound only) | Single 36-arrow distance; rank 1 shot 358/360 |

### Phase 2 — Performance analysis

| Capability | Detail |
| --- | --- |
| Content-based input discovery | Matched on filename fragments **and** required columns |
| Backup and lock-file avoidance | `.before-*.xlsx` and `~$*.xlsx` never selected |
| Dataset merging | National + international into one history per athlete |
| Competition identity | Name + date + **age level** |
| Round averaging | Rounds 1–3 averaged into one score per competition |
| Exact-duplicate collapse | Round 1 is often published twice; 77 rows removed |
| Low-score exclusion | Below 400/720 treated as retirements, reported not silent |
| Non-person name exclusion | State and club headings read as names |
| Structural name matching | Reordering, initials, missing parts, misspellings |
| ID conflict detection | Reported by default; `--split-conflicting-ids` to act |
| Confirmed aliases | Human-confirmed name pairs suppressed from the report |
| Profile join | AAI id first, then unambiguous name only |
| Age category | From date of birth as at the run date |
| Distance-constrained benchmarks | The benchmark must match the distance shot |
| Three metrics | Potential, Average, Form |
| Piecewise-linear scoring | Exact at anchors, monotone, capped above |
| Selectable tail model | `to-zero` (default) or `extend` |
| Final Points | Equal-weight mean of the three point scores |
| Dynamic competition columns | One per competition, newest first, `0` for non-entry |
| Audit sheets | `Athlete Report`, `Excluded Scores`, `ID Conflicts` |
| Graceful lock handling | A locked workbook does not cost the other two |

### Maintenance tooling

| Tool | Purpose |
| --- | --- |
| `clean_master.py` | Remove mis-read header rows and junk from the master |
| `fix_ids.py` | Repair **misread** ids — dropped leading zeros, transpositions |
| `fix_athlete_ids.py` | Reassign results **filed under the wrong archer's id** |
| `map_player_ids.py` | Map World Archery player ids to AAI ids |
| `validate_benchmarks.py` | 9 independent checks on Phase 1 output |
| `validate_performance.py` | 6 independent checks per workbook on Phase 2 output |
| `validate_eliminations.py` | 16 independent checks on the elimination master; `--deep` re-reads every PDF to prove no bracket page was missed, `--sample N` prints matches to check by hand |

### Data corrections applied

| Correction | Rows | Result |
| --- | --- | --- |
| Parneet Kaur / Avneet Kaur | 1 | Separated |
| Prabal Pratap / Harsh Kumar | 3 | Separated |
| 11 profile-confirmed conflicts | 24 | Separated |
| Yuvraj, Shivani, Parth Sushant Salunkhe | 3 | Reassigned |
| Non-person names | 5 | Excluded |
| Ashok Limba / Ashok Kumar | 0 | Confirmed one archer; alias recorded |

ID conflicts reduced **41 → 20**. The remainder are spelling variants under the correct
id and need no action.

---

## Known limitations

| # | Limitation | Severity | Notes |
| --- | --- | --- | --- |
| 1 | 20 AAI ids still flagged as possible collisions | Low | Reported in every workbook, never silent |
| 2 | 68 athletes have no profile row | Low | Rated, but with blank DOB and state |
| 3 | Competition cells rounded to whole numbers | Low | Full precision in `Athlete Report` |
| 4 | Phase 2 rebuilds everything each run | Low | ~30 s |
| 5 | Senior compound has no Olympic source | None | Compound is not an Olympic event; reported as an explained shortfall |
| 6 | Para-archery not covered | By design | Documents kept separate in `Results/Para/` |
| 7 | Elimination data not yet used by the rating engine | Medium | Extracted and validated; Phase 2 still reads qualification only |
| 7a | Some bracket pages need an answer before their document completes | Low | By design — the page is named, with a picture; answering once is remembered by content hash |
| 8 | Windows-oriented path handling | Low | Works elsewhere; the long-path logic is a no-op off Windows |
| 9 | Backups accumulate in `Results/` | Low | Manual cleanup |
| 10 | No CI | Medium | Suite is offline and CI-ready |

---

## Roadmap

> **Nothing below is implemented.** Ordered by value per unit of effort.

### Near term

| Item | Value | Effort | Notes |
| --- | --- | --- | --- |
| **Match-play metrics in the rating engine** | High | Medium | The elimination master is written and validated; Phase 2 does not read it yet. Win rate, round reached, results against higher seeds, shoot-off record and knockout consistency are all arithmetic over the rows that now exist |
| **Continuous integration** | High | Low | The 247 tests are fully offline; a workflow file is all that is missing |
| **Trend metrics** | High | Low | Form vs. Potential over time shows *direction*, which a snapshot cannot |
| **Peer comparison columns** | Medium | Low | Rank within state, category or squad |
| **Backup retention policy** | Low | Low | Keep the last N `.before-*` files |
| **Resolve the 20 id conflicts** | Medium | Low | Human input, then two CSV lines each |

### Medium term

| Item | Value | Effort | Notes |
| --- | --- | --- | --- |
| **Incremental Phase 2 rebuild** | Medium | Medium | Cache per-competition merges keyed by input hash |
| **SQLite backend** | High | Medium | Removes Excel locking entirely; workbooks become an export. The writer layer is already isolated |
| **Dashboard** | High | Medium | Streamlit or Power BI over the three workbooks |
| **Automated scheduling** | Medium | Low–Medium | Weekly scrape + rebuild; all commands are non-interactive with the right flags |
| **Record-linkage for athlete identity** | Medium | Medium | Would reduce residual conflicts systematically rather than case by case |
| **Split the 948-line extractor** | Medium | Medium | Separate section-walking from row-building |

### Longer term

| Item | Value | Effort | Caution |
| --- | --- | --- | --- |
| **REST API** | Medium | Medium | Only worthwhile after a database backend |
| **Selection-support tooling** | High | High | Needs outcome data the system does not hold — match results, not just qualification |
| **Cloud deployment** | Low | High | Solves a problem the project does not currently have |
| **AI-generated athlete insights** | Medium | Medium | A rating is defensible; a generated narrative needs careful grounding and a human in the loop |
| **Predictive modelling** | Medium | High | Requires elimination and outcome data first |

### Explicitly not planned

| Not doing | Reason |
| --- | --- |
| Scraping the HTML site | The JSON API is the same data without the fragility |
| Auto-merging conflicting AAI ids | Demonstrably unsafe — would have discarded 427 legitimate rows |
| Removing the clarification workflow | Guessing an age category silently corrupts a whole event |
| Weather or venue adjustment | Not captured in the source documents at all |

---

## Development history

| Phase | Delivered | Key decisions |
| --- | --- | --- |
| **Framework** | Extraction pipeline with no extraction logic | Registry-based extension points; strict layer separation |
| **Extraction rules** | `extractors/archery/` | Ask rather than infer on ambiguity; provenance on every value |
| **International scraping** | `scrapers/worldarchery/` | Use the JSON API, not the HTML site |
| **Phase 1 — Benchmarks** | `benchmarks/`, `build_benchmarks.py` | 720 validation from arrow faces; validity per category |
| **Phase 2 — Rating** | `analysis/`, `build_performance_analysis.py` | Competition key includes level; `to-zero` tail; piecewise-linear scoring |
| **Data quality** | Three correction CSVs and their tooling | Corrections as data, not code; report rather than auto-merge |
| **Documentation** | This set of five documents | — |

### Bugs found and fixed along the way

| Bug | How it surfaced | Fix |
| --- | --- | --- |
| Competition list pagination silently ignored | `page` vs `Page` in the API | Corrected, plus a stall guard and a regression test |
| Round 1 double-counted | Validator disagreed with the pipeline on 18 athletes | Exact-duplicate collapse in both |
| Validator hung instead of failing | Reintroducing the paging bug hung the suite | Request cap in the test stub |
| Two archers averaged under one id | Conflict report | Correction tooling; 41 → 20 conflicts |
| Profile lookup missed a real athlete | User challenged "not in profile" | Spelling differs between files; documented |

---

*Maintained alongside the code. Update the Implemented section when behaviour changes,
and move items out of Roadmap as they land.*
