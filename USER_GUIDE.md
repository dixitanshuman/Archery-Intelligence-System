# User Guide

**How to operate the Archery Result Analysis system.**

Written for coaches, analysts and high-performance staff. No programming knowledge is
assumed — but you will be typing commands into a terminal.

For what the system is, see [README.md](README.md).

---

## Contents

1. [First-time setup](#1-first-time-setup)
2. [Understanding the output files](#2-understanding-the-output-files)
3. [The four routine tasks](#3-the-four-routine-tasks)
4. [Adding new national results](#4-adding-new-national-results)
5. [Adding new international results](#5-adding-new-international-results)
6. [Refreshing the benchmarks](#6-refreshing-the-benchmarks)
7. [Rebuilding the athlete ratings](#7-rebuilding-the-athlete-ratings)
8. [Fixing data problems](#8-fixing-data-problems)
9. [Checking the results are right](#9-checking-the-results-are-right)
10. [Troubleshooting](#10-troubleshooting)
11. [Command reference card](#11-command-reference-card)
12. [Glossary](#12-glossary)

---

## 1. First-time setup

You need **Python 3.12 or newer**. Check with `py --version`.

Open a terminal in the project folder and run these two commands once:

```bash
python -m venv .venv
```

```bash
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Confirm it worked:

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

You should see `136 passed`. If you do, the system is ready.

> **Every command in this guide starts with `.venv/Scripts/python.exe`.** That is the
> project's own Python, with the right libraries installed. Using plain `python` will
> usually fail with a "module not found" error.

---

## 2. Understanding the output files

Everything you need is in the **`Results/`** folder.

### The three files you will actually use

| File | What it contains |
| --- | --- |
| `70m Performance Analysis.xlsx` | Recurve senior and junior archers — 916 athletes |
| `60m Performance Analysis.xlsx` | Recurve sub-junior archers — 576 athletes |
| `50m Performance Analysis.xlsx` | All compound archers — 1,176 athletes |

Each has four sheets:

| Sheet | Purpose |
| --- | --- |
| **Sheet1** | The main table — one row per archer, sorted best first |
| **Athlete Report** | How each archer was matched and benchmarked, with full-precision scores |
| **Excluded Scores** | Scores left out of the analysis, and why |
| **ID Conflicts** | AAI ids that appear to name two different archers |

### Reading Sheet1

| Column | Meaning |
| --- | --- |
| `PlayerName`, `AAI ID`, `DOB`, `Age` | Who the archer is |
| `Category` | `U-18`, `U-21` or `21 or above`, by World Archery's calendar-year rule: it changes on 1 January, not on a birthday. `Age` is the true age today |
| `Gender`, `State/Unit`, `Event` | Profile details |
| `Compcount` | How many competitions they have shot at this distance |
| **`Final Points`** | **The headline 0–100 rating** |
| `Peak Points` | Rating of their Peak Score |
| `Form Points` | Rating of their Form Score (blank if there is none) |
| `Consistency Points` | Rating of their Consistency Score (blank if there is none) |
| `Consistency Score` | Average of their scores with the highest and lowest 10% dropped (nothing is dropped below 10 scores); blank unless 4 scores are left (3 for under-18) |
| `Peak Score` | Average of their best 8 scores (6 for under-21, 4 for under-18), out of 720 |
| `Form Score` | Average of their best scores in the last 12 months - the best 4 (3 for under-18); blank if there are none |

A **blank** cell means the measure could not be worked out - too few scores, or none in
the last 12 months - and never means a score of zero. `Final Points` is still shown for
an archer with a blank: it is blended from the measures that do exist.
| Everything after | One column per competition, newest first. `0` means they did not enter |

### What the rating means

The 0–100 scale is anchored to **world-class performance**:

| Points | Equivalent to |
| --- | --- |
| **100** | The best qualification score in the world in that category |
| **90** | Third in the world |
| **75** | Eighth in the world |
| **50** | The cut for the world's last 32 |
| **Below 50** | Below world top-32 standard; the rating falls to 0 once the score is 50 points under the 50 mark |

So an archer scoring **85 Final Points** is performing close to, but below, world
top-3 level. An archer at **45** is below the world top-32 cut. Because most domestic
archers sit below the world elite, **scores in the 40s are normal and not a failure** —
they are a precise position on a world scale.

---

## 3. The four routine tasks

```mermaid
flowchart TD
    A["New AAI result PDFs arrive"] --> A1["Task 1 — Extract"]
    B["New international results"] --> B1["Task 2 — Scrape"]
    C["A World Cup or Championship finishes"] --> C1["Task 3 — Refresh benchmarks"]
    A1 --> D["Task 4 — Rebuild ratings"]
    B1 --> D
    C1 --> D
    D --> E["Open the three workbooks"]
```

**Task 4 always comes last.** Nothing you do in tasks 1–3 appears in the athlete files
until you rebuild them.

---

## 4. Adding new national results

### Step 1 — Put the PDFs in place

Copy the new AAI result PDFs into:

```text
Results/Incomplete/
```

Do not rename them. The system uses the filename to help work out event categories.

> **Para-archery documents belong in `Results/Para/`**, not `Incomplete/`. They are
> deliberately out of scope and the system will not process them.

### Step 2 — See what is waiting

```bash
.venv/Scripts/python.exe main.py --status
```

This processes nothing. It tells you how many files are waiting and whether any
earlier document has an unanswered question.

### Step 3 — Process them

```bash
.venv/Scripts/python.exe main.py --all
```

You will see a line per document. Processing a document takes anything from seconds to
several minutes — scanned documents needing OCR are much slower.

Each document is read **twice over**: its qualification tables, then its elimination
brackets. The run summary reports both:

```text
  qualification rows  : 217
  elimination matches : 349
```

Successfully processed PDFs **move themselves** to `Results/Complete/`. Anything that
fails stays in `Incomplete/` so you can see what still needs attention. A document is
only finished when *both* halves have been read — a bracket page that cannot be read
leaves the whole document waiting, exactly as an ambiguous heading does.

> **Re-adding PDFs you have already processed.** The system recognises them by content
> and does not extract them twice. If they were processed before elimination extraction
> existed, they are re-opened for their brackets alone: the elimination workbook gains
> their matches and `Master_Results.xlsx` is left exactly as it is, so any ID corrections
> you have applied to it are safe. Note that the original in `Results/Complete/` stays
> where it is and the re-added copy joins it as `… (1).pdf`; delete whichever you do not
> want, or run with `--no-move` to leave the copy in `Incomplete/`.

### Step 4 — Answer any questions

Some documents have event headings that do not state an age category — a heading that
just says `RECURVE WOMEN` in a tournament covering several age groups. Others have a
bracket page whose columns cannot be read with confidence: an archer left unpaired, a
formula error printed where a score belongs. The system will not guess at either. It
asks:

```bash
.venv/Scripts/python.exe main.py --interactive
```

You will be shown the document, the page and the heading, and asked which category
applies. Answer once and it is remembered permanently.

Valid answers:

| Answer | Meaning |
| --- | --- |
| `Senior` | Apply Senior to all of that heading's tables |
| `Senior, Junior, Sub Junior` | One per table, in order |
| `ordinal` | First table Senior, second Junior, third Sub Junior |

A question about a **bracket page** looks different. It names the file and the page,
says what could not be read, and points at a picture of that page written to
`Logs/state/elimination_pages/`:

```text
… page 42: the elimination bracket for Recurve Men Sub Junior could not be read
with confidence - the 'FINAL' column has 5 archer(s), which cannot be paired into
matches (first: 'Atharva Sharma', last: 'HIMANSHU SHARMA'). Extract the rest of the
document and record this page as unread?
```

Open the picture, compare it with what the message says, and answer:

| Answer | Meaning |
| --- | --- |
| `yes` | Take the rest of the document and record this page as unread. The omission is written into the document's `Issues` sheet, never lost |
| `no` | Leave the document in `Incomplete/`. Use this when the page looks readable and the failure needs investigating |

### Step 5 — Rebuild the ratings

```bash
.venv/Scripts/python.exe build_performance_analysis.py
```

---

## 5. Adding new international results

This fetches Indian athletes' results from the World Archery website.

```bash
.venv/Scripts/python.exe scrape_international.py
```

By default it covers the last two years. To go further back:

```bash
.venv/Scripts/python.exe scrape_international.py --years 4
```

It is safe to interrupt and re-run — competitions already collected are skipped.

### If new athletes appear

World Archery identifies athletes by its own player id, which must be mapped to an AAI
id:

```bash
.venv/Scripts/python.exe map_player_ids.py
```

It maps everything it can automatically, then asks you about the rest one at a time.

---

## 6. Refreshing the benchmarks

Run this **after a major international competition** — an Olympics, World
Championships, World Cup stage or Youth Championships.

```bash
.venv/Scripts/python.exe build_benchmarks.py
```

This takes **about 4–5 minutes** and needs an internet connection.

### What it does automatically

- Finds the last 3 Olympics, 5 World Championships, 12 World Cup stages and 5 Youth
  Championships.
- Checks each one actually shot a standard **720 round** and rejects it if not.
- Takes the scores of the archers finishing **1st, 2nd, 3rd and 32nd**.
- Recalculates all 12 category benchmarks.

New competitions enter the window and the oldest fall out. **You never edit a benchmark
by hand.**

### Reading the output

The run prints any rejected competitions with the reason, for example:

```text
skip   2025-06-03  Antalya 2025 Hyundai Archery World Cup stage - arrow faces score up to 11, not 10
```

That is the system working correctly — Antalya 2025 used a different scoring system, so
including it would distort the benchmarks.

### Rebuilding without the internet

```bash
.venv/Scripts/python.exe build_benchmarks.py --from-cache
```

Rebuilds the workbooks from the last collection in under 5 seconds.

---

## 7. Rebuilding the athlete ratings

```bash
.venv/Scripts/python.exe build_performance_analysis.py
```

Takes about 30 seconds. **Close the three workbooks in Excel first** — Excel locks open
files and the system cannot overwrite them.

### Reading the summary

```text
  athlete-competition scores : 12844
  competitions               : 97
  rows excluded              : 107
  repeated rows removed      : 77
  AAI ids naming 2 athletes  : 20 (KEPT - see ID Conflicts sheet)
  profile matches by name    : 9
  athletes with no profile   : 68
```

| Line | What it means | Action |
| --- | --- | --- |
| `rows excluded` | Scores left out — retirements, non-person names | Check `Excluded Scores` if it jumps |
| `repeated rows removed` | Duplicate rows collapsed | Normal |
| `AAI ids naming 2 athletes` | Possible id collisions | Review `ID Conflicts` |
| `athletes with no profile` | Not in the roster; still rated, but no DOB or state | Add them to the roster if you can |

---

## 8. Fixing data problems

Three editable tables in the main project folder. Open them in Excel or Notepad, add a
line, save as CSV.

### Problem: one archer's results are filed under another archer's ID

Edit **`id_corrections.csv`**:

```text
wrong_aai_id,player_name,correct_aai_id,note
AAI-2068,Avneet Kaur,AAI-4768,AAI-2068 is Parneet Kaur
```

Then preview and apply:

```bash
.venv/Scripts/python.exe fix_athlete_ids.py --dry-run
```

```bash
.venv/Scripts/python.exe fix_athlete_ids.py
```

The dry run shows exactly which rows would move. The real run backs up the master
first. Safe to run repeatedly — already-applied corrections match nothing.

### Problem: a state or club name appears as an archer's name

Occasionally a heading is read as a name — rows named `haryana` or `rspb`. Edit
**`excluded_names.csv`**:

```text
player_name,note
haryana,state name read as an athlete name
```

Those rows are dropped and listed in `Excluded Scores`.

### Problem: the ID Conflicts sheet flags one archer as two people

Sometimes an archer legitimately appears under two very different names — `AAI-9750` is
both "Ashok Limba" and "Ashok Kumar". Once you have confirmed it is one person, edit
**`confirmed_aliases.csv`**:

```text
aai_id,alias_name,note
AAI-9750,Ashok Kumar,confirmed same archer
```

This changes no data — it just stops the conflict being reported, so that sheet stays a
list of real problems.

### Deciding which table to use

```mermaid
flowchart TD
    A{"What is wrong?"}
    A -- "results under the wrong archer's id" --> B["id_corrections.csv<br/>then fix_athlete_ids.py"]
    A -- "the 'name' is not a person" --> C["excluded_names.csv"]
    A -- "one archer, two names, both correct" --> D["confirmed_aliases.csv"]
    A -- "the id itself is a typo" --> E["fix_ids.py"]
    B --> F["Rebuild ratings"]
    C --> F
    D --> F
    E --> F
```

**After any of these, rebuild the ratings.**

---

## 9. Checking the results are right

Two commands verify the outputs independently:

```bash
.venv/Scripts/python.exe validate_benchmarks.py
```

```bash
.venv/Scripts/python.exe validate_performance.py
```

Both print a list of checks. You want to see:

```text
ALL CHECKS PASSED
```

These are not a formality — they re-calculate every number from the original data and
compare. If something has gone wrong, they say which check failed and for which athlete.

### Spot-checking against the World Archery website

For any competition in the benchmarks, open:

```text
https://www.worldarchery.sport/competition/<ID>/<slug>/results#!/qualification/<CODE>/individual
```

where `<CODE>` is `RM`, `RW`, `CM`, `CW`, `RU21M`, `RU18W` and so on. Compare the scores
of ranks 1, 3, 8 and 32 with the `Qualification Scores` sheet of
`Benchmark_Raw_Data.xlsx`.

---

## 10. Troubleshooting

| What you see | What it means | What to do |
| --- | --- | --- |
| `LOCKED 50m Performance Analysis.xlsx` | The file is open in Excel | Close it, re-run |
| `Could not find these inputs: …` | An input file was renamed or moved | Put it back in `Results/`, or check its column headers are unchanged |
| `ConnectionError: Could not fetch …` | No internet, or World Archery is slow | Check your connection and re-run. Use `--from-cache` to rebuild benchmarks offline |
| `136 passed` becomes failures | Something in the code changed | Do not use the outputs; contact your developer |
| A document stays in `Incomplete/` | It failed or has a question | Run `main.py --status`, then `--interactive` |
| An archer is missing from a workbook | All their scores were filtered out | Check `Excluded Scores` and `ID Conflicts` |
| An archer's score looks too low | A retirement may be dragging the average | Check `Excluded Scores`; the 400 threshold should have caught it |
| Two archers appear merged | Shared AAI id | Fix via `id_corrections.csv` (§8) |
| `python: command not found` | Wrong Python | Use `.venv/Scripts/python.exe` |

### If a run is interrupted

Nothing is lost. Everything written so far is saved, and re-running continues from
where it stopped:

| Command | On re-run |
| --- | --- |
| `main.py` | Skips documents already processed |
| `scrape_international.py` | Skips competitions already collected |
| `build_benchmarks.py` | Starts fresh (use `--from-cache` for the last good collection) |
| `build_performance_analysis.py` | Always rebuilds completely — safe to re-run any time |

---

## 11. Command reference card

### Everyday

```bash
.venv/Scripts/python.exe main.py --status
```
```bash
.venv/Scripts/python.exe main.py --all
```
```bash
.venv/Scripts/python.exe build_performance_analysis.py
```
```bash
.venv/Scripts/python.exe validate_performance.py
```

### Periodic

```bash
.venv/Scripts/python.exe scrape_international.py
```
```bash
.venv/Scripts/python.exe build_benchmarks.py
```
```bash
.venv/Scripts/python.exe validate_benchmarks.py
```

### Data fixes

```bash
.venv/Scripts/python.exe fix_athlete_ids.py --dry-run
```
```bash
.venv/Scripts/python.exe map_player_ids.py
```

### Useful options

| Option | On | Effect |
| --- | --- | --- |
| `--dry-run` | most commands | Show what would happen, change nothing |
| `--status` | `main.py` | Report pending work only |
| `--interactive` | `main.py` | Answer questions on screen |
| `--limit 3` | `main.py` | Process only three documents |
| `--from-cache` | `build_benchmarks.py` | Rebuild offline |
| `--years 4` | `scrape_international.py` | Widen the window |
| `-v` | most commands | More detail on screen |

---

## 12. Glossary

| Term | Meaning |
| --- | --- |
| **720 round** | A standard qualification: 72 arrows, maximum 720 points |
| **Qualification** | The ranking round shot before head-to-head elimination |
| **AAI ID** | Archery Association of India athlete number, `AAI-1234` |
| **Peak Score** | Average of an archer's best 8 competition scores (6 for under-21, 4 for under-18) |
| **Consistency Score** | Average of their scores with the highest and lowest 10% dropped; blank unless 4 scores are left (3 for under-18) |
| **Form Score** | Average of their best 4 scores in the last 12 months (3 for under-18); blank if there are none |
| **Final Points** | The headline rating: a weighted blend of the Peak (35%), Consistency (25%) and Form (40%) points, worked out over whichever of the three exist |
| **Benchmark** | A world-class reference score for one category and measure |
| **Anchor** | A benchmark score tied to a fixed rating (100, 90, 75 or 50) |
| **Category** | Age group: `U-18`, `U-21`, `21 or above` |
| **Event Level** | The age section of a competition: Senior, Junior, Sub Junior |
| **Master** | The combined workbook holding every extracted result |
| **Ledger** | The record of which documents have been processed |
| **Clarification** | A question the system asks rather than guessing |
| **Conflict** | One AAI id that appears to belong to two archers |

---

*Questions this guide does not answer are probably in [README.md](README.md).*
