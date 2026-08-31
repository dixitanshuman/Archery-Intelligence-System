# Developer Guide

**How to extend and maintain the Archery Result Analysis codebase.**

Assumes you have read [README.md](README.md) and
[SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md).

---

## Contents

1. [Getting productive in 20 minutes](#1-getting-productive-in-20-minutes)
2. [Coding conventions](#2-coding-conventions)
3. [The extension points](#3-the-extension-points)
4. [Common tasks, step by step](#4-common-tasks-step-by-step)
5. [Testing](#5-testing)
6. [Working with the World Archery API](#6-working-with-the-world-archery-api)
7. [Working with Excel](#7-working-with-excel)
8. [Windows-specific hazards](#8-windows-specific-hazards)
9. [Traps and hard-won lessons](#9-traps-and-hard-won-lessons)
10. [Debugging recipes](#10-debugging-recipes)
11. [Code review checklist](#11-code-review-checklist)
12. [Technical debt register](#12-technical-debt-register)

---

## 1. Getting productive in 20 minutes

### Setup

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt
```

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

### Read these five files, in this order

| # | File | Why |
| --- | --- | --- |
| 1 | `config.py` | Every knob in the system, with the reasoning in comments |
| 2 | `core/models.py` | The contract everything else speaks |
| 3 | `benchmarks/rules.py` | The clearest example of "rules as data" |
| 4 | `analysis/scoring.py` | The scoring model, with the rejected alternatives documented |
| 5 | `analysis/merge.py` | The messiest real-world problem in the project |

> **Module docstrings carry the reasoning.** They explain *why* a thing is done that
> way, usually with the evidence that forced it. Read them before changing behaviour —
> most surprising code here is surprising for a documented reason.

### Verify you can run the whole thing

```bash
.venv/Scripts/python.exe build_performance_analysis.py --dry-run
```

Writes nothing, exercises every module in Phase 2, finishes in ~30 s.

---

## 2. Coding conventions

| Convention | Rule |
| --- | --- |
| **Future annotations** | `from __future__ import annotations` at the top of every module |
| **Type hints** | On every public function and dataclass field |
| **Value types** | `@dataclass(frozen=True, slots=True)` |
| **Mutable aggregates** | `@dataclass(slots=True)` with `field(default_factory=...)` |
| **Public API** | Declare `__all__` in every module |
| **Logging** | `logger = get_logger(__name__)`. Never `print` in library code — CLIs print |
| **Errors** | Raise from `core.errors`. Never bare `Exception` |
| **Private helpers** | Leading underscore; not in `__all__` |
| **Line length** | ~95 characters |
| **Imports** | stdlib, third-party, project — separated, alphabetical within groups |

### Docstring style

Module docstrings explain **why the module exists and what forced its design**:

```python
"""Deciding whether a qualification round is the standard 720.

Benchmarks are only comparable if every score behind them was shot over the
same round...

Two real cases in the current data make this necessary:

* **Antalya 2025 World Cup stage 3** trialled a scoring system with an 11-point
  inner ring. Rank one shot 589 - a number that is neither a 720 score nor
  obviously wrong, so nothing but the arrow faces gives it away.
"""
```

Function docstrings state what the function returns and any non-obvious rule:

```python
def benchmark_category(category: str | None, group: DistanceGroup) -> str | None:
    """The age category constrained to what *group*'s distance supports.

    Returns ``None`` when the athlete has no category at all, which the caller
    reports rather than guessing at.
    """
```

### Comment style

Comment the **decision**, not the mechanics:

```python
# A page that opens on the same competition as the last one means
# the feed is not advancing. Left alone that is an infinite loop, so
# it is raised rather than logged.
```

Not:

```python
# check if first == previous_first     ← says nothing the code doesn't
```

---

## 3. The extension points

```mermaid
flowchart TD
    Q{"What are you adding?"}
    Q -- "a file format" --> L["extractors/loaders/"]
    Q -- "a field to extract" --> S["extractors/schema.py"]
    Q -- "a validation rule" --> V["extractors/validators.py"]
    Q -- "an extraction strategy" --> ST["extractors/strategies.py"]
    Q -- "a benchmark source / rank / anchor" --> B["benchmarks/rules.py"]
    Q -- "a performance metric" --> SC["analysis/scoring.py"]
    Q -- "an output workbook" --> C["analysis/categories.py"]
    Q -- "a path or threshold" --> CF["config.py"]
    Q -- "a data correction" --> CSV["*.csv in the root"]
```

### The registry pattern

Loaders, extractors, strategies and validators are all registered by name in a
`core.registry.Registry`. The core pipeline never imports an implementation directly,
which is why optional dependencies stay optional.

```python
from extractors.loaders.base import LOADERS, DocumentLoader

class DocxLoader(DocumentLoader):
    name = "docx"

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".docx"})

    def load(self, path, config): ...

LOADERS.register(DocxLoader.name, DocxLoader())
```

Then add `.docx` to `ExtractionConfig.supported_extensions`. No pipeline change.

---

## 4. Common tasks, step by step

### 4.1 Add a benchmark source

Edit `benchmarks/rules.py`:

```python
SOURCES = (
    ...,
    CompetitionSource("Asian Games", "Asian Games", 3, frozenset({SENIOR})),
)
```

`_check_rules()` runs at import and will fail loudly if the tables disagree. Nothing
else changes — discovery, extraction, statistics and the workbook all read `SOURCES`.

**Verify:** `python build_benchmarks.py --dry-run --categories RM`

### 4.2 Add a rank or change an anchor

```python
RANKS = (1, 2, 3, 8, 32)
RANK_ANCHORS = {1: 100, 2: 95, 3: 90, 8: 75, 32: 50}
```

The workbook widens automatically — `benchmark_columns()` derives headers from the
rules. `validate_benchmarks.py` picks up the new anchors too.

> The generated workbook will no longer match `Benchmarks.xlsx`, so
> `test_generated_workbook_matches_the_supplied_template` will fail. That test is
> guarding a deliberate contract — update the template or the test knowingly.

### 4.3 Add a performance metric

1. Add to `MEASURES` in `analysis/scoring.py`.
2. Add the field to `PerformanceMetrics` and compute it in `compute_metrics()`.
3. Add the column to `PLAYER_COLUMNS` in `analysis/workbook.py` and to
   `_player_values()`.
4. Add the check to `validate_performance.py`.
5. Add a test.

### 4.4 Add an output distance group

Edit `analysis/categories.py`:

```python
DISTANCE_GROUPS = (
    ...,
    DistanceGroup("18m", "Recurve", "18m Indoor Analysis.xlsx", (U21, SENIOR_CATEGORY)),
)
```

The pipeline builds it, the CLI writes it, the validator checks it.

### 4.5 Change the scoring curve

`analysis/scoring.py` → `score_to_points()`. The tail model is already pluggable via
`TAIL_MODELS`. To add a third:

1. Add the constant and include it in `TAIL_MODELS`.
2. Add the branch in `score_to_points()`.
3. Document the trade-off in the module docstring — the existing two are documented
   with their measured effect on real data, and yours should be too.
4. Add tests covering the anchors, monotonicity and the tail.

### 4.6 Support a new document layout

Extraction is the hardest area. The order to work in:

```mermaid
flowchart LR
    A["1 · Inspect the PDF<br/>words + geometry"] --> B["2 · document_header.py<br/>name, venue, date"]
    B --> C["3 · headings.py<br/>bow, gender, age"]
    C --> D["4 · layout.py<br/>lines and columns"]
    D --> E["5 · rows.py<br/>score groups"]
    E --> F["6 · Test on one real file"]
```

Use `--dry-run --no-move --file "<fragment>"` while iterating so nothing is written and
nothing moves.

### 4.7 Support a new bracket layout

Elimination brackets live in `extractors/archery/elimination/`, and each module holds
one decision. Work outwards from whichever one is wrong:

```mermaid
flowchart LR
    A["rounds.py<br/>is the column heading recognised?"] --> B["columns.py<br/>are the columns found?"]
    B --> C["tokens.py<br/>are the values read?"]
    C --> D["bracket.py<br/>are the archers paired?"]
    D --> E["reader.py<br/>is the category right?"]
    E --> F["records.py<br/>is the row shaped right?"]
```

Symptoms map onto modules directly:

| What you see | Where to look |
| --- | --- |
| The page is not treated as a bracket at all | `rounds.py` — the heading vocabulary; then `columns.py` `_is_header` |
| Scores land one round too far right | `columns.py` — the label-containment rule |
| A unit appears as an opponent | `bracket.py` `_split_line` — the "third block of letters" rule |
| A target number is read as a score | `bracket.py` `_score_columns` and `_pull_back` |
| An unfamiliar score notation is dropped | `tokens.py` `parse_score` |
| Every bracket is filed under the wrong age | `headings.py` — the age vocabulary, shared with qualification |

Three tools make this quick, all read-only:

```bash
python -m pytest tests/test_eliminations.py -q
python validate_eliminations.py --sample 10
python validate_eliminations.py --deep
```

The tests build brackets from word coordinates rather than PDFs, which is the interface
the parser actually has — one test states one layout quirk. Add the quirk you found as
a test before fixing it; the four layout families already there show the shape.

---

## 5. Testing

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

136 tests, ~2 seconds, **no network and no real documents**.

| File | Covers |
| --- | --- |
| `test_pipeline.py` | End-to-end pipeline, error containment, ledger |
| `test_excel_writer.py` | Individual and master workbooks, locking |
| `test_validators.py` | Rules and normalisers |
| `test_paths.py` | Long paths, illegal characters |
| `test_worldarchery_api.py` | Pagination, catalogue, eligibility |
| `test_benchmarks.py` | Round validation, selection, statistics, template match |
| `test_analysis.py` | Scoring curve, merging, identity, categories |

### Testing philosophy

**Pin the rules that would fail silently.** A test that only restates the implementation
is worth little; a test that encodes a real-world rule is worth a lot.

```python
def test_single_36_arrow_distance_is_rejected():
    """Madrid 2026 compound: one distance, 358 out of 360, not a 720 round."""
```

**Make regressions fail fast, not hang.** The API stub caps itself at 20 requests
because an early version of the pagination test *hung* when the bug was reintroduced —
useless in CI:

```python
_MAX_REQUESTS = 20   # a regression must fail a test, not hang the suite
```

**Verify the test catches the bug.** Reintroduce the fault and confirm the test fails
before trusting it.

### Writing a test with the stub API

```python
class StubApi:
    def qualification_block(self, competition_id, category): ...
    def arrows(self, competition_id, category, athlete_id): ...
```

Duck-typed — no inheritance needed. See `tests/test_benchmarks.py`.

---

## 6. Working with the World Archery API

### The client

```python
from scrapers.worldarchery.api import WorldArcheryApi

api = WorldArcheryApi(delay=0.4, retries=3, timeout=45.0)
```

Rate-limited and retrying by default. **Keep the delay** — this is a public resource
being read at a polite pace.

### Known quirks

| Quirk | Detail |
| --- | --- |
| Page parameter is `Page` | Lowercase `page` is accepted and silently ignored |
| Server-side filters do not work | `Level`, `SubLevel`, `ComSubLevel` are all ignored — filter client-side |
| `RBP=ALL` is slow | ~133 s for the full archive; it has its own 240 s timeout |
| Errors arrive inside `items` | `_data()` detects a dict where a list belongs |
| `Format` is unreliable | Same `FmtId` for 360 and 720 compound rounds; `null` for Antalya 2025 |
| Encoding is genuine UTF-8 | A `?` in console output is the Windows console, not corrupt data |

### Adding an endpoint

```python
def my_endpoint(self, competition_id: int) -> list[dict]:
    """One-line summary of what it returns."""
    return self._data("CONTENTCODE", CompId=competition_id)
```

`_data()` handles rate limiting, retries, the `items` unwrap and error detection.

---

## 7. Working with Excel

### Reading

```python
workbook = load_workbook(long_path(path), read_only=True, data_only=True)
```

`read_only=True` streams rather than loading everything; `data_only=True` reads cached
formula values.

### Writing

Always through the writer modules, never ad hoc — they handle styling, column widths,
number formats and value coercion.

### The locking reality

Excel takes an exclusive OS lock on any open workbook. Always handle it:

```python
try:
    path = write_workbook(book, target, ...)
except PermissionError:
    print(f"  LOCKED  {target.name} - close it in Excel and re-run")
    continue          # never let one locked file cost the others
```

### Gotchas

| Gotcha | Handling |
| --- | --- |
| `~$name.xlsx` lock files | Skipped by `analysis/sources.py` |
| `.before-*.xlsx` backups | Excluded by pattern from discovery |
| Row limit 1,048,576 | `max_master_rows` stops short with a clear error |
| Column limit 16,384 | Not currently near it — 111 columns at most |
| Values must be primitives | `utils.helpers.coerce_display()` |

---

## 8. Windows-specific hazards

### Long paths

Source filenames in this corpus exceed 200 characters. Combined with an output
directory, they overflow `MAX_PATH` (260).

```python
from utils.paths import long_path, path_exists

load_workbook(long_path(path))     # \\?\ prefixed
if path_exists(path):              # length-safe exists()
```

**Never use bare `Path.exists()` or pass a raw path to a file API.**

### Filenames

`utils.paths.safe_stem()` strips illegal characters and bounds length, disambiguating
with a short content hash — so two long names that truncate identically do not collide.

### Console encoding

The Windows console cannot render every Unicode character. `_SafeStreamHandler`
survives it. A `?` on screen does not mean the stored data is wrong — check the bytes
before "fixing" an encoding bug that is not there.

---

## 9. Traps and hard-won lessons

Each of these cost real debugging time. They are documented in code as well.

### 9.1 A competition is not (name, date)

One tournament runs Senior and Junior events on the same days; an archer can enter
both with different scores. **724 such entries exist.** Keying on name and date alone
silently merges them.

```python
CompetitionKey(name, day, level)   # level is not optional
```

### 9.2 Round one is often published twice

Once in the qualification table, again as the first group of the multi-round table.
Averaging without deduplication weights that round double — it affected 18 athletes in
the 50m file.

The **validator had this bug while the pipeline was correct**, which is exactly why the
validator must be written independently and then reconciled.

### 9.3 Most name mismatches are the same person

250 AAI ids carry more than one spelling. Only ~15 are genuinely two archers. Splitting
on string difference would have discarded 427 legitimate rows.

`analysis/identity.py` compares names structurally — reordering, initials, missing
parts — and errs towards *same*, because a wrongly split athlete silently loses results
while a wrongly merged one is caught by the conflict report.

### 9.4 The profile file spells names differently

The roster has "Parth Sushant Sa**u**nkhe"; the master has "Sa**l**unkhe". A name-based
lookup reporting "not in profile" **is not proof of absence**.

### 9.5 Metadata cannot identify a 720 round

Only the arrow faces can. See `benchmarks/rounds.py`.

### 9.6 The tail model choice is not cosmetic

`extend` ties 27–40% of athletes at exactly 0. Any change here should be measured
against real data, not reasoned about in the abstract.

### 9.7 Age is current; competitions are historical

An archer who shot sub-junior events in 2024 may be 19 today. Benchmark selection
follows the **distance actually shot**, not today's age category.

---

## 10. Debugging recipes

### Trace one document

```bash
.venv/Scripts/python.exe main.py --file "Ambaji" --dry-run --no-move -v
```

Then filter the event stream:

```bash
grep '"current_file":"<name>"' Logs/runs/<run_id>.jsonl
```

### Inspect what the pipeline actually built, without writing files

```python
from analysis.pipeline import PerformancePipeline
from analysis.profiles import ProfileIndex
from analysis.scoring import load_benchmark_rows
from analysis.sources import read_sheet, resolve_sources
from config import Settings

s = Settings.from_env()
src = resolve_sources((s.paths.master_excel_path.parent, s.paths.project_root))
p = PerformancePipeline(
    profiles=ProfileIndex(read_sheet(src["profiles"])),
    benchmarks=load_benchmark_rows(read_sheet(src["benchmarks"])),
)
out = p.run(read_sheet(src["national"]), read_sheet(src["international"]))
```

Now inspect `out.workbooks`, `out.merge.dropped`, `out.merge.id_conflicts`.

### Check one athlete end to end

```python
book = [b for b in out.workbooks if b.group.distance == "50m"][0]
a = next(x for x in book.athletes if x.aai_id == "AAI-5048")
print(a.name, a.category, a.benchmark_label, a.metrics, a.notes)
```

### Rebuild benchmarks without touching the network

```bash
.venv/Scripts/python.exe build_benchmarks.py --from-cache
```

---

## 11. Code review checklist

- [ ] Tests pass: `pytest tests/ -q`
- [ ] The matching validator passes after regenerating output
- [ ] No hard-coded path, threshold or filename — it belongs in `config.py` or a rules file
- [ ] No new dependency `core` → anything but `utils`
- [ ] `extractors` and `processors` still do not import each other
- [ ] Module docstring explains *why*, not just *what*
- [ ] New behaviour has a test that would fail without it
- [ ] Errors come from `core.errors`; no bare `except Exception` without a comment
- [ ] Long paths go through `utils.paths`
- [ ] `PermissionError` handled anywhere a workbook is written
- [ ] Anything a non-developer might need to change lives in a CSV, not code
- [ ] User-visible counts in the README updated if they changed materially

---

## 12. Technical debt register

| # | Item | Impact | Fix sketch |
| --- | --- | --- | --- |
| 1 | 20 unresolved AAI id conflicts | Low — reported, not silent | Needs human input per case; consider a review UI |
| 2 | 68 athletes with no profile row | Low — blank DOB/state, still rated | Extend the roster, or accept |
| 3 | Phase 2 reprocesses everything | ~30 s per run | Cache per-competition merges keyed by input hash |
| 4 | Competition cells rounded for display | Hand-recomputation drifts | Already mitigated by `Athlete Report`; could add a precision toggle |
| 5 | `.before-*.xlsx` backups accumulate | Disk only | Retention policy in the maintenance scripts |
| 6 | `extractors/archery/extractor.py` is 948 lines | Hard to navigate | Split section-walking from row-building |
| 7 | No CI | Regressions found late | The suite is offline and would run unchanged |
| 8 | Benchmark statistics duplicated in the validator | Intentional, but drift is possible | Keep — independence is the point; reconcile deliberately |

---

*If you change behaviour documented here, update this file in the same commit.*
