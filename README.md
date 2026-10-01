# Archery Result Analysis

**A data pipeline that turns Indian archery competition documents and World Archery
results into per-athlete performance ratings, measured against world-class benchmarks.**

| | |
| --- | --- |
| **Language** | Python 3.12.7 |
| **Interface** | Command line |
| **Storage** | Excel workbooks and JSON — no database |
| **Platform** | Windows (path handling is Windows-aware; the code is otherwise portable) |
| **Tests** | 136, all passing, no network required |

### Documentation map

| Document | Read it for |
| --- | --- |
| **README.md** (this file) | The complete system: what it does, how, and how to run and maintain it |
| [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) | Architecture, module dependencies, sequence and ER diagrams |
| [USER_GUIDE.md](USER_GUIDE.md) | Operating the system day to day, without reading code |
| [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) | Extending the codebase, conventions, extension points |
| [CHANGELOG.md](CHANGELOG.md) | What is built today, and the roadmap |

A print-ready PDF of this manual, with every diagram drawn, is at
[`Archery Result Analysis - Technical Manual.pdf`](Archery%20Result%20Analysis%20-%20Technical%20Manual.pdf), in the repository root. Regenerate it — or the
other four documents — with:

```bash
python build_docs_pdf.py --all
```

---

### What the repository holds, and what it does not

**This repository is the machinery, not the archive.** Every module, migration,
test and document needed to build the results is here. The results themselves
are not.

| Not committed | Size | What it is |
| --- | --- | --- |
| `Results/` | ~570 MB | The entire archive — source PDFs in `Complete/` and `Incomplete/`, the master workbooks, one workbook per document, the generated reports, and the `.before-*.xlsx` snapshots each correction left behind |
| `Logs/` | ~220 MB | Run logs and extraction state |
| `.env`, `credentials/` | — | The database URL, the Google OAuth client secret, and the cached token |
| `survey.json`, `.worklist.json`, `.match.json`, `.group*.json`, … | — | Working notes from past extraction runs, referenced by no code |

Two reasons, and either alone would be enough.

**It is personal data.** The archive names individual archers, carries their
AAI registration numbers and, increasingly, their dates of birth — including
junior and sub-junior competitors, who are children. That belongs in a
controlled store, not in a repository that can be forked, cloned or made public
by a single click.

**It is derived, and it is large.** Nothing in `Results/` is written by hand.
The agents rebuild all of it: **National Hero** ingests the PDFs from the Drive
folder, **International Superstar** harvests World Archery, and
`build_database.py --refresh` projects the workbooks into Postgres. Committing
570 MB of regenerable binary workbooks — most of it near-identical snapshots
that differ by one corrected cell — would make the history unusable and buy
nothing.

**The correction decisions are committed**, because those are the expensive
part and they are not regenerable:

| File | Holds |
| --- | --- |
| `wa_athlete_decisions.csv` | Every World Archery athlete matched to an AAI number, with the reasoning |
| `identity_pins.csv` | Archers whose identity is fixed by hand against a defective register |
| `confirmed_aliases.csv`, `id_corrections.csv`, `blank_id_fills.csv` | Confirmed aliases, misprinted ids, and filled blanks |
| `roster_duplicates.csv`, `excluded_names.csv` | Known duplicate roster entries, and names that are not archers |

Re-running an extractor is cheap. Re-deciding that two spellings are the same
person is not.

#### Starting from a fresh clone

No manual setup. `PathConfig.ensure_directories()` in [config.py](config.py)
creates the whole tree on first run, then:

```bash
cp .env.example .env          # fill in DATABASE_URL, place the OAuth files
python build_database.py --create
python -m national_hero --dry-run
```

> **Git is not a backup for the archive.** The national corpus exists in the
> Drive folder and in your local `Results/`, and nowhere else. If those two
> copies matter, back them up somewhere that is designed to hold them.

---

## Table of contents

1. [Project overview](#1-project-overview)
2. [System architecture](#2-system-architecture)
3. [Folder structure](#3-folder-structure)
4. [Data flow](#4-data-flow)
5. [Module documentation](#5-module-documentation)
6. [Input files](#6-input-files)
7. [Output files](#7-output-files)
8. [Benchmark generation](#8-benchmark-generation)
9. [Performance analysis](#9-performance-analysis)
10. [Data relationships](#10-data-relationships)
11. [Execution guide](#11-execution-guide)
12. [Updating the system](#12-updating-the-system)
13. [Configuration](#13-configuration)
14. [Error handling](#14-error-handling)
15. [Validation procedures](#15-validation-procedures)
16. [Future improvements](#16-future-improvements)
17. [Developer notes](#17-developer-notes)

---

## 1. Project overview

### Purpose

Archery India publishes competition results as PDF documents — hundreds of pages of
scoring tables, one document per tournament. World Archery publishes international
results through a web application. Neither source is analysable as published. A coach
asking *"how good is this archer, really?"* has no way to answer it without reading
dozens of documents by hand.

This project answers that question numerically and reproducibly.

### Problem statement

Three problems, each addressed by a distinct phase of the system:

| # | Problem | Solution |
| --- | --- | --- |
| 1 | Results live in unstructured PDFs and a web app | Extraction engine + API scraper produce two standardised datasets |
| 2 | A score means nothing without a reference point | Benchmarks derived from the world's highest-level competitions |
| 3 | An athlete's record is scattered across many competitions | Per-athlete aggregation and rating against those benchmarks |

### Overall objective

Produce three workbooks — one per shooting distance — where **each row is one archer**,
carrying their identity, their performance metrics, a 0–100 rating against world
benchmarks, and their complete competition history.

### High-level architecture

```mermaid
flowchart TD
    subgraph SRC["Data sources"]
        PDF["AAI result PDFs<br/>Results/Incomplete"]
        WA["World Archery<br/>JSON API"]
        PROF["Player profile roster<br/>12,513 athletes"]
    end

    subgraph P1["Phase 0 — Data acquisition"]
        EXT["Extraction engine<br/>main.py"]
        SCR["International scraper<br/>scrape_international.py"]
    end

    subgraph P2["Phase 1 — Benchmarks"]
        BM["Benchmark generator<br/>build_benchmarks.py"]
    end

    subgraph P3["Phase 2 — Rating"]
        PERF["Performance engine<br/>build_performance_analysis.py"]
    end

    NAT[("Master_Results.xlsx<br/>15,364 rows")]
    INT[("Master_Results_International.xlsx<br/>312 rows")]
    BMF[("Benchmarks_Generated.xlsx<br/>12 categories")]
    OUT[("70m / 60m / 50m<br/>Performance Analysis.xlsx")]

    PDF --> EXT --> NAT
    WA --> SCR --> INT
    WA --> BM --> BMF
    NAT --> PERF
    INT --> PERF
    PROF --> PERF
    BMF --> PERF
    PERF --> OUT
```

### Technologies used

| Technology | Role | Why |
| --- | --- | --- |
| **pdfplumber** | PDF text + word/table geometry | Word-level coordinates make column-aware parsing possible |
| **rapidocr-onnxruntime** + **pypdfium2** | OCR fallback for scanned PDFs | Pure wheels — no Tesseract or Poppler binaries to install |
| **openpyxl** | Excel read/write | Every input and output in this project is a workbook |
| **python-dateutil** | Tolerant date parsing | Competition dates appear in many formats |
| **pytest** | Test suite | 136 tests, all offline |

There is deliberately **no database, no web server and no cloud dependency**. The
system runs from a single folder on one machine, and its outputs are files the
end users already know how to open.

---

## 2. System architecture

### Layered design

The codebase is organised in layers with a strict one-way dependency rule.

```mermaid
flowchart TD
    CLI["Entry points<br/>main.py · scrape_international.py<br/>build_benchmarks.py · build_performance_analysis.py"]

    subgraph APP["Application layer"]
        PROC["processors/<br/>batch orchestration, Excel, ledger"]
        SCRAPE["scrapers/<br/>World Archery API client"]
        BENCH["benchmarks/<br/>benchmark generation"]
        ANAL["analysis/<br/>performance rating"]
    end

    subgraph DOM["Domain layer"]
        EXTR["extractors/<br/>documents to records"]
    end

    subgraph FOUND["Foundation"]
        CORE["core/<br/>models, errors, registry"]
        UTILS["utils/<br/>paths, logging, helpers"]
        CONF["config.py<br/>every tunable setting"]
    end

    CLI --> APP
    APP --> DOM
    APP --> FOUND
    DOM --> FOUND

    style FOUND fill:#e8f4ea
    style DOM fill:#eef2fb
    style APP fill:#fdf3e7
```

**The rule:** `processors` and `extractors` never import each other. Both depend on
`core`. That is what lets the extraction schema change without touching the pipeline,
and the pipeline change without touching extraction.

`benchmarks` and `analysis` are later additions that follow the same discipline: each
is a self-contained package with a thin CLI on top, reusing `config`, `utils` and
`core.errors` but owning its own domain logic.

### The three phases

```mermaid
flowchart LR
    subgraph PH0["Phase 0 · Acquisition"]
        direction TB
        A1["Extract PDFs"] --> A2["Scrape World Archery"]
    end
    subgraph PH1["Phase 1 · Benchmarks"]
        direction TB
        B1["Select elite competitions"] --> B2["Extract ranks 1/3/8/32"] --> B3["Compute P/A/F"]
    end
    subgraph PH2["Phase 2 · Rating"]
        direction TB
        C1["Merge histories"] --> C2["Compute P/A/F"] --> C3["Convert to points"]
    end
    PH0 --> PH1 --> PH2
```

Each phase is independently runnable and re-runnable. Phase 1 does not read Phase 0's
output — it goes to World Archery directly for elite results — so a benchmark refresh
does not require re-extracting anything.

---

## 3. Folder structure

```text
Archery Result Analysis/
│
├── main.py                          Entry point: PDF extraction pipeline
├── scrape_international.py          Entry point: World Archery scraper (Indian athletes)
├── build_benchmarks.py              Entry point: Phase 1 benchmark generation
├── build_performance_analysis.py    Entry point: Phase 2 athlete rating
├── validate_benchmarks.py           Independent verification of Phase 1 output
├── validate_performance.py          Independent verification of Phase 2 output
│
├── clean_master.py                  Maintenance: remove junk rows from the master
├── fix_ids.py                       Maintenance: repair misread AAI ids (typos)
├── fix_athlete_ids.py               Maintenance: reassign mis-filed AAI ids
├── map_player_ids.py                Maintenance: World Archery player id -> AAI id
├── build_vbf_profile.py             Utility: squad subset of the profile master
├── build_docs_pdf.py                Utility: render the documentation to PDF
│
├── config.py                        ** EVERY TUNABLE SETTING LIVES HERE **
├── requirements.txt                 Pinned dependencies with rationale
│
├── id_corrections.csv               Data table: results filed under the wrong id
├── excluded_names.csv               Data table: Name values that are not people
├── confirmed_aliases.csv            Data table: name pairs confirmed as one archer
├── vbf_athletes.csv                 Data table: the VBF squad list
│
├── core/                            Depends on nothing but utils and the stdlib
│   ├── models.py                    FieldValue, ExtractedRecord, ExtractionResult, reports
│   ├── errors.py                    Exception hierarchy (expected failures vs. bugs)
│   └── registry.py                  Generic name -> implementation registry
│
├── utils/                           Cross-cutting concerns
│   ├── paths.py                     Windows long-path and filename safety
│   ├── logger.py                    Human log + JSON Lines event stream
│   └── helpers.py                   Hashing, whitespace, timing, chunking
│
├── extractors/                      Knows about documents. Knows nothing about Excel.
│   ├── schema.py                    ** THE FILE YOU EDIT ** — field and rule definitions
│   ├── extractor.py                 BaseExtractor + the schema-driven engine
│   ├── strategies.py                Where a value comes from (regex, column, constant)
│   ├── validators.py                Rules and normalisers + the validation engine
│   ├── loaders/
│   │   ├── base.py                  DocumentLoader ABC, LoadedDocument, Word geometry
│   │   ├── pdf_loader.py            pdfplumber-backed PDF loader
│   │   └── ocr_loader.py            OCR fallback for scanned PDFs
│   └── archery/                     The live extraction logic for AAI documents
│       ├── document_header.py       Competition name, venue, date from page 1
│       ├── headings.py              Event heading interpretation (bow, gender, age)
│       ├── layout.py                Geometry-aware line and cell reconstruction
│       ├── rows.py                  Athlete row parsing and score-group detection
│       └── extractor.py             Orchestrates the above into output rows
│
├── processors/                      Knows about files and Excel. Knows nothing about fields.
│   ├── pipeline.py                  Batch orchestration and the composition root
│   ├── file_processor.py            The per-document pipeline
│   ├── excel_writer.py              Individual workbooks + master append (file-locked)
│   ├── scanner.py                   Finding work in Results/Incomplete
│   ├── ledger.py                    Content-hash record of what has been processed
│   ├── clarification.py             Questions, answers and the answer store
│   └── mover.py                     Moving originals on success
│
├── scrapers/
│   └── worldarchery/
│       ├── api.py                   JSON client: competitions, qualification, arrows
│       ├── categories.py            Category codes -> the output schema
│       └── scraper.py               Indian international results -> its own workbook
│
├── benchmarks/                      Phase 1 — international benchmarks
│   ├── rules.py                     ** EDIT HERE ** — sources, counts, ranks, anchors
│   ├── rounds.py                    Is this qualification a standard 720 round?
│   ├── discovery.py                 Which competitions satisfy the rules
│   ├── extraction.py                Standings -> the four wanted ranks
│   ├── statistics.py                Peak / Consistency / Form
│   ├── workbook.py                  The two Phase 1 workbooks
│   ├── pipeline.py                  Wires the above together
│   └── cache.py                     Persist a collection so it can be recomputed offline
│
├── analysis/                        Phase 2 — athlete performance analysis
│   ├── sources.py                   Finds input workbooks by content, not filename
│   ├── records.py                   Competition identity and score value types
│   ├── merge.py                     National + international -> one history per athlete
│   ├── identity.py                  Whether two spellings name the same archer
│   ├── profiles.py                  Player profile lookup (AAI id, then name)
│   ├── categories.py                Age category, distance split, benchmark selection
│   ├── scoring.py                   P/A/F metrics and the score -> points model
│   ├── workbook.py                  The three performance workbooks
│   └── pipeline.py                  Wires the above together
│
├── tests/                           136 pytest tests, all offline
│   ├── conftest.py                  Isolated Settings fixture, test loader
│   ├── test_pipeline.py             End-to-end pipeline behaviour
│   ├── test_excel_writer.py         Workbook writing and master append
│   ├── test_validators.py           Validation and normalisation rules
│   ├── test_paths.py                Long-path and filename safety
│   ├── test_worldarchery_api.py     API client, pagination, catalogue
│   ├── test_benchmarks.py           Phase 1: round validation, selection, statistics
│   └── test_analysis.py             Phase 2: scoring curve, merging, identity
│
├── Results/                         All data in and out
│   ├── Incomplete/                  Source PDFs waiting to be processed  (0 files)
│   ├── Complete/                    Successfully processed originals    (43 files)
│   ├── Para/                        Para-archery PDFs — deliberately out of scope (10)
│   ├── Individual Excels/           One workbook per source document    (43 files)
│   ├── Master_Results.xlsx          National master        15,364 rows x 20 cols
│   ├── Master_Results_Elimination.xlsx  Match play: Matches + Final Ranks sheets
│   ├── Master_Competitions.xlsx     One row per competition, with its type
│   ├── Master_Results_International.xlsx  International    312 rows x 22 cols
│   ├── player_profile_master.xlsx   Athlete roster         12,513 rows x 9 cols
│   ├── player_id_map.xlsx           WA player id -> AAI id 102 rows
│   ├── Benchmarks_Generated.xlsx    Phase 1 deliverable    12 rows x 13 cols
│   ├── Benchmark_Raw_Data.xlsx      Phase 1 raw dataset    454 scores
│   ├── 70m Performance Analysis.xlsx  916 athletes x 86 cols
│   ├── 60m Performance Analysis.xlsx  576 athletes x 40 cols
│   ├── 50m Performance Analysis.xlsx  1,176 athletes x 111 cols
│   └── *.before-*.xlsx              Automatic backups taken by maintenance scripts
│
├── Logs/
│   ├── extraction.log               Rotating human-readable log
│   ├── runs/                        One JSON Lines event stream per run (32 runs)
│   └── state/
│       ├── processing_ledger.jsonl  Append-only record of processed documents (52)
│       ├── clarification_answers.json  Operator answers, so a question is asked once
│       └── benchmark_dataset.json   Cached Phase 1 collection for offline rebuilds
│
└── Benchmarks.xlsx                  The supplied benchmark template (structure reference)
```

### Why the folders are shaped this way

| Folder | Principle |
| --- | --- |
| `core/` | Zero project dependencies, so anything may import it without cycles |
| `extractors/` | Document knowledge only — never mentions Excel |
| `processors/` | File and Excel knowledge only — never mentions fields |
| `benchmarks/`, `analysis/` | Self-contained phases, each with one editable rules file |
| `Results/` | Every file a user cares about is here, and nowhere else |
| `Logs/state/` | Durable state that makes runs resumable |

---

## 4. Data flow

### End-to-end pipeline

```mermaid
flowchart TD
    RAW["Raw AAI PDFs<br/>Results/Incomplete"]
    SCAN["Scan and hash"]
    LEDG{"Seen before?"}
    LOAD["Load: pdfplumber<br/>OCR fallback if no text layer"]
    PARSE["Parse: header, headings,<br/>geometry, athlete rows"]
    AMB{"Ambiguous?"}
    ASK["Record clarification<br/>leave file in place"]
    VALID["Validate + normalise"]
    WRITE["Write individual workbook<br/>Append to master"]
    MOVE["Move original to Complete"]

    NAT[("Master_Results.xlsx")]
    WAAPI["World Archery API"]
    SCRAPE["scrape_international.py<br/>Indian athletes only"]
    INT[("Master_Results_International.xlsx")]

    BENCH["build_benchmarks.py<br/>elite competitions"]
    BMRAW[("Benchmark_Raw_Data.xlsx")]
    BMF[("Benchmarks_Generated.xlsx")]

    PROF[("player_profile_master.xlsx")]
    PERF["build_performance_analysis.py"]
    OUT70[("70m Performance Analysis.xlsx")]
    OUT60[("60m Performance Analysis.xlsx")]
    OUT50[("50m Performance Analysis.xlsx")]

    RAW --> SCAN --> LEDG
    LEDG -- "yes, succeeded" --> SKIP["Skip"]
    LEDG -- "no" --> LOAD --> PARSE --> AMB
    AMB -- "yes" --> ASK
    AMB -- "no" --> VALID --> WRITE --> MOVE
    WRITE --> NAT

    WAAPI --> SCRAPE --> INT
    WAAPI --> BENCH --> BMRAW --> BMF

    NAT --> PERF
    INT --> PERF
    PROF --> PERF
    BMF --> PERF
    PERF --> OUT70 & OUT60 & OUT50
```

### What moves between phases

| Stage | Input | Output | Volume today |
| --- | --- | --- | --- |
| Extraction | 43 PDFs | National master | 15,364 rows |
| Scraping | World Archery API | International master | 274 result rows + 38 markers |
| Benchmark generation | World Archery API | Benchmark table | 454 scores → 12 × 12 values |
| Performance analysis | 4 workbooks | 3 workbooks | 12,844 scores → 2,668 athlete rows |

---

## 5. Module documentation

### 5.1 `config.py` — configuration root

| | |
| --- | --- |
| **Purpose** | Single source of truth for every path, threshold and policy switch |
| **Inputs** | `DOCEX_*` environment variables (optional) |
| **Outputs** | A frozen `Settings` object |
| **Dependencies** | Standard library only |

Five frozen dataclasses — `PathConfig`, `ExtractionConfig`, `ExcelConfig`,
`LoggingConfig`, `BehaviourConfig` — aggregated into `Settings`. Nothing else in the
codebase hard-codes a path, a threshold or a file extension.

```python
settings = Settings.from_env()   # applies DOCEX_* overrides
settings.validate()              # fails fast on nonsense
```

### 5.2 `core/` — the foundation

| Module | Purpose | Key types |
| --- | --- | --- |
| `models.py` | The contract between extraction and processing | `FieldValue`, `ExtractedRecord`, `ExtractionResult`, `ProcessingReport`, `RunSummary` |
| `errors.py` | Expected failures vs. bugs | `DocumentExtractionError` and 11 subclasses |
| `registry.py` | The generic extension point | `Registry` |

Every value carries a **confidence** and a **`FieldSource`** describing where it came
from — page, locator, strategy, raw text. That is what makes the `Provenance` sheet
possible and what lets the pipeline decide between accepting, asking and failing.

### 5.3 `utils/` — cross-cutting

| Module | Handles |
| --- | --- |
| `paths.py` | Windows `MAX_PATH` (via `\\?\` prefixes), illegal filename characters, unique-path derivation |
| `logger.py` | Two sinks: rotating human log, and one JSON Lines stream per run. Run id and current file propagate via `contextvars` |
| `helpers.py` | SHA-256 hashing, whitespace normalisation, Excel value coercion, timing |

Path handling is not incidental: source filenames in this corpus exceed 200
characters, which overflows `MAX_PATH` once combined with an output directory.

### 5.4 `extractors/` — documents to records

```mermaid
sequenceDiagram
    participant FP as FileProcessor
    participant L as PdfLoader
    participant O as OcrPdfLoader
    participant E as ArcheryResultsExtractor
    participant V as ValidationEngine
    participant X as EliminationExtractor

    FP->>L: load(path)
    L-->>FP: LoadedDocument (pages, words, tables)
    alt no usable text layer
        FP->>O: load(path)
        O-->>FP: LoadedDocument (OCR words)
    end
    FP->>E: extract(document)
    E->>E: parse_document_header()
    E->>E: group_lines() — geometry
    E->>E: parse_heading() per section
    E->>E: parse_row() per athlete
    alt heading or level ambiguous
        E-->>FP: ClarificationRequired
    end
    E-->>FP: ExtractionResult (records + issues)
    FP->>V: validate(result)
    V-->>FP: issues, normalised values
    FP->>X: extract(document, qualification records)
    X->>X: find_sections() — round labels give the columns
    X->>X: read_section() per bracket
    alt a column cannot be paired
        X-->>FP: ClarificationRequired (file, page, picture)
    end
    X-->>FP: match + placing records
```

The elimination phase runs **after** validation, so the qualification rules see
exactly the records they were written for and neither phase can fail the other's
checks. It is given the qualification records because that is where a bracket name
acquires its AAI id.

| Module | Responsibility |
| --- | --- |
| `loaders/base.py` | `DocumentLoader` ABC; `Word` carries x/y geometry |
| `loaders/pdf_loader.py` | pdfplumber: page text, word coordinates, tables |
| `loaders/ocr_loader.py` | Renders pages with pypdfium2, recognises with RapidOCR |
| `archery/document_header.py` | Competition name, venue, date — anchored on the first date |
| `archery/headings.py` | Bow style, gender, age category from a section heading |
| `archery/layout.py` | Clusters words into visual lines and columns; finds AAI/KID ids |
| `archery/rows.py` | Score groups by arithmetic, then confirmed by column position |
| `archery/extractor.py` | Orchestrates all of the above; raises clarifications |
| `archery/elimination/rounds.py` | What a bracket column is called and where it sits in the progression |
| `archery/elimination/tokens.py` | The small shapes a bracket is made of: scores, shoot-offs, byes, ordinals, targets |
| `archery/elimination/columns.py` | Which column of the bracket a fragment of a line belongs to |
| `archery/elimination/bracket.py` | Pairing a column's archers into matches and deciding who won |
| `archery/elimination/reader.py` | Walking the document, holding categories together across pages |
| `archery/elimination/records.py` | The match and placing schema; the AAI id join; the match-count check |
| `archery/elimination/roster.py` | The national athlete list, grouped by bow style and gender, plus the document's own directory of ids |
| `archery/competition.py` | What kind of competition a document describes, and the one-row summary of it |
| `archery/elimination/extractor.py` | Entry point; the questions raised rather than guesses |
| `schema.py` | Declarative field/record/validator definitions |
| `validators.py` | Registered rules and normalisers |

**Why two passes over score groups.** Groups are first found by arithmetic (two
numbers and their total), then confirmed by x-position. Some layouts interleave a
tens count and an X count after each distance, so several column strides are tried
and the one explaining the most groups wins.

### 5.5 `processors/` — files and Excel

| Module | Responsibility |
| --- | --- |
| `pipeline.py` | Composition root: builds collaborators once, iterates documents |
| `file_processor.py` | The per-document pipeline; returns a `ProcessingReport` |
| `excel_writer.py` | Individual workbook per document; master append behind a file lock |
| `scanner.py` | Finds processable files, skipping directories and unsupported types |
| `ledger.py` | Append-only JSON Lines keyed by **content hash**, not filename |
| `clarification.py` | Durable question/answer store; deferred or interactive provider |
| `mover.py` | Moves the original to `Complete` on success — and only then |

The ledger is keyed by content hash, so renaming a PDF does not cause reprocessing,
and re-adding a duplicate under a new name is detected.

### 5.6 `scrapers/worldarchery/` — the API client

| Module | Responsibility |
| --- | --- |
| `api.py` | `WorldArcheryApi`: rate-limited, retrying JSON client |
| `categories.py` | The 12 in-scope category codes → event/level/gender/distance |
| `scraper.py` | `InternationalScraper`: Indian athletes → international master |

The public site is an Angular application over two JSON hosts. Talking to those hosts
directly removes every fragile part of web scraping — no CSS selectors, no lazy
loading, no pagination widgets — and returns exactly the data the site displays.

**Endpoints used**

| Endpoint | Returns |
| --- | --- |
| `api.worldarchery.org/v3/COMPETITIONS/` | Competition list, with `Level` / `SubLevel` tags |
| `api.worldarchery.sport/?content=QUAIND` | Qualification standings for one competition + category |
| `api.worldarchery.sport/?content=QUAINDARROWS` | One athlete's scorecard, arrow by arrow |

Two ways to read the competition list are exposed, and the difference matters:

| Method | Cost | Use |
| --- | --- | --- |
| `competitions(since, until)` | ~1.5 s per 100-row page | Walking a recent date window |
| `catalogue()` | ~133 s for all ~830 | When the whole archive is needed (benchmarks) |

> **Known API trap.** The page parameter is `Page`, capitalised. The lowercase
> `page` is accepted and silently ignored — the response still reports page 0. A
> stall guard raises if a page repeats, and a regression test pins the spelling.

### 5.7 `benchmarks/` — Phase 1

| Module | Responsibility |
| --- | --- |
| `rules.py` | **Edit here.** Sources, competition counts, ranks, anchors, category row order |
| `discovery.py` | Filters the catalogue to candidates per source and category |
| `rounds.py` | Decides whether a qualification is a standard 720 round |
| `extraction.py` | Reads ranks 1/3/8/32 from standings |
| `statistics.py` | Peak / Consistency / Form per category per rank |
| `workbook.py` | Writes the benchmark and raw-data workbooks |
| `pipeline.py` | Walks the rules, category by category |
| `cache.py` | Saves a collection to JSON so it can be recomputed with no network |

### 5.8 `analysis/` — Phase 2

| Module | Responsibility |
| --- | --- |
| `sources.py` | Finds inputs by filename fragments **and** required columns |
| `records.py` | `CompetitionKey` (name + date + level), `AthleteScore` |
| `merge.py` | Round averaging, deduplication, thresholds, conflict detection |
| `identity.py` | Structural name comparison — reordering, initials, misspellings |
| `profiles.py` | Profile lookup by AAI id, then by unambiguous name |
| `categories.py` | Age category, distance split, distance-constrained benchmark row |
| `scoring.py` | P/A/F metrics; piecewise-linear score → points |
| `workbook.py` | The three output workbooks and their audit sheets |
| `pipeline.py` | One athlete row per workbook |

---

## 6. Input files

### 6.1 AAI result PDFs — `Results/Incomplete/*.pdf`

| | |
| --- | --- |
| **Source** | Archery Association of India competition documents |
| **Format** | PDF, text-layer or scanned |
| **Consumed by** | `main.py` |
| **Validation** | Minimum 200 characters of text, at least 50% of pages carrying text; otherwise OCR is attempted |

Files are moved to `Results/Complete/` on success and left in place on failure.

### 6.2 `Results/Master_Results.xlsx` — national qualification results

Sheet `Master`, 15,364 rows × 20 columns.

| Column | Meaning |
| --- | --- |
| `source_file`, `source_sha256`, `record_type`, `record_index`, `extracted_at`, `run_id`, `min_confidence` | Provenance, prepended to every row |
| `Comp_Name` | Competition name as published |
| `Comp_Date` | Start date, `DD-MM-YYYY` |
| `Venue` | City, state |
| `AAI_ID` | Athlete identifier, `AAI-<digits>` |
| `Name` | Athlete name as printed |
| `Gender` | `Male` / `Female` |
| `Event Distance` | `70m` / `60m` / `50m` |
| `Event Level` | `Senior` / `Junior` / `Sub Junior` |
| `Event Name` | `Recurve` / `Compound` |
| `Round` | `1`, `2` or `3` — all qualification rounds |
| `Score 1`, `Score 2` | The two half scores |
| `Total` | Always computed as `Score 1 + Score 2`, never read from the document |

**Validation rules:** `Total` must be ≤ 720; `Event Name` must be Recurve or Compound
(Indian Round and Barebow are skipped at extraction); team events are never extracted.

### 6.3 `Results/Master_Results_International.xlsx`

Sheet `Master`, 312 rows × 22 columns. Same schema plus `wa_competition_id` and
`wa_player_id`.

> **Important:** 38 of those rows have `record_type = "(no Indian athletes)"`. They are
> markers recording that a competition was scraped and held no Indian entrants, so it
> is not re-fetched. **Every consumer must filter them out.**

### 6.4 `Results/player_profile_master.xlsx` — athlete roster

Sheet `Sheet1`, 12,513 rows × 9 columns.

| Column | Used for |
| --- | --- |
| `aai_member_id` | Primary key, joins to `AAI_ID` |
| `player_name` | Fallback join key |
| `dob` | Age and age category |
| `age` | Present, but the pipeline recomputes age from `dob` |
| `gender` | Benchmark row selection |
| `state_association` | The `State/Unit` output column |
| `association_name`, `playing_category`, `profile_image` | Available, not currently used in outputs |

### 6.5 `Results/player_id_map.xlsx`

Sheet `PlayerIdMap`, 102 rows. Maps World Archery `player_id` → `aai_id`. Produced by
`map_player_ids.py` and already applied to the international master.

### 6.6 Correction tables (project root)

| File | Columns | Purpose |
| --- | --- | --- |
| `id_corrections.csv` | `wrong_aai_id, player_name, correct_aai_id, note` | Results filed under another athlete's id |
| `excluded_names.csv` | `player_name, note` | Values in `Name` that are not people |
| `confirmed_aliases.csv` | `aai_id, alias_name, note` | Name pairs confirmed as one archer |
| `vbf_athletes.csv` | `player_name, aai_id, note` | The VBF squad list — see §7.1 |

All are read on every run. Adding a line requires no code change.

### 6.7 `Benchmarks.xlsx` — the supplied template

The original blank template. Its 12 row labels and 13 column headers define the
structure that `Benchmarks_Generated.xlsx` reproduces exactly; a test asserts the match.

---

## 7. Output files

| File | Produced by | Contents |
| --- | --- | --- |
| `Results/Individual Excels/<doc>.xlsx` | `main.py` | Per-document: one sheet per record type (`Results`, `Eliminations`, `Elimination Ranks`), plus `Document`, `Provenance`, `Issues` |
| `Results/Master_Results.xlsx` | `main.py` | Every extracted qualification row from every document |
| `Results/Master_Results_Elimination.xlsx` | `main.py` | `Matches` — one row per elimination match — and `Final Ranks` — the placings the brackets print. See §9.5 |
| `Results/Master_Competitions.xlsx` | `main.py` | One row per competition: name, date, venue, **type** (NRT, Final NRT, National Championship, Selection Trial, Khelo India Games …), the categories and draw sizes it ran, and how much was extracted from it |
| `Results/Master_Results_International.xlsx` | `scrape_international.py` | Indian athletes' international qualification rows |
| `Results/Benchmark_Raw_Data.xlsx` | `build_benchmarks.py` | `Qualification Scores` (454) + `Competition Selection` audit trail |
| `Results/Benchmarks_Generated.xlsx` | `build_benchmarks.py` | `Sheet1` (12 × 13, template-identical) + `Sample Detail` |
| `Results/70m/60m/50m Performance Analysis.xlsx` | `build_performance_analysis.py` | `Sheet1` + `Athlete Report` + `Excluded Scores` + `ID Conflicts` |
| `Logs/runs/*.jsonl` | Every run | Structured event stream |
| `Logs/state/*.json(l)` | Every run | Ledger, clarification answers, benchmark cache |
| `Results/Player_Profile_VBF.xlsx` | `build_vbf_profile.py` | Squad subset of the profile master — see §7.1 |
| `Results/*.before-*.xlsx` | Maintenance scripts | Automatic backups before any destructive edit |

### 7.1 Squad subsets — `build_vbf_profile.py`

```bash
python build_vbf_profile.py
```

Writes `Results/Player_Profile_VBF.xlsx` with the profile master's **exact
columns, order, header style and column widths**, carrying only the athletes
named in `vbf_athletes.csv`. Only rows are filtered; nothing else changes.

```text
player_name,aai_id,note
Akshita Akshita,AAI-0300,confirmed - four roster entries are named Akshita
Aman Patil,,
```

Leave `aai_id` blank to match by name; fill it in to pin a record.

**Matching** runs a three-tier cascade, tightest first, and the first tier that
matches anything wins — a loose rule can never dilute a tight one:

| Tier | Rule | Example |
| --- | --- | --- |
| `exact` | Same name parts, ignoring case, spacing and repeats | `Mannat Mannat` → `Mannat` |
| `contains-all-parts` | Every requested part appears in the roster name | `Mahek Pathan` → `PATHAN MAHEK JAKIRKHAN` |
| `contains-all-parts-fuzzy` | The same, allowing a dropped or inserted letter | `Tamanna` → `Tamnna Deshwal` |

**It never guesses.** Several candidates, or none, both stop and ask — showing
each candidate's date of birth, gender, state and bow style so they can be told
apart. Answers are written back into the CSV, so an athlete is asked about once.
`--report` lists the problems without prompting or writing, and the output file
is created only when every athlete has been resolved.

Two rules from `same_person` are deliberately dropped when searching a roster
of thousands: initials are not expanded (it would collide `Mihir Apar` with
`A.M. Anand`) and whole-string similarity is not used (at any useful threshold
it also pairs `Ishan Khatri` with `Vihaan Khatri`, a different, younger archer).

To build a different squad, point it at another list:

```bash
python build_vbf_profile.py --list squad_2027.csv --output Player_Profile_2027.xlsx
```

---

## 8. Benchmark generation

### The question it answers

*What score does a world-class result actually look like, in each category?*

### Competition selection

Competitions are selected by **World Archery's own `SubLevel` tag** — the tag printed
on each card on the results website — not by name matching. That is what keeps the
World Cup *Final* out of the World Cup *Stage* count, and the Youth Olympics out of
the Olympics count.

| Tag | Take | Feeds |
| --- | --- | --- |
| `Summer Olympic Games` | last 3 | Senior |
| `World Archery Championships` | last 5 | Senior |
| `World Cup Stage` | last 12 | Senior |
| `World Archery Youth Championships` | last 5 | Junior (U21) and Sub Junior (U18) |

```mermaid
flowchart TD
    CAT["Fetch full catalogue<br/>RBP=ALL, ~830 competitions"]
    FILT["Filter by SubLevel tag<br/>+ category actually run"]
    SORT["Sort newest first"]
    LOOP{"Have N valid<br/>competitions?"}
    READ["Read qualification standings"]
    ROUND{"Standard 720 round?"}
    TAKE["Take ranks 1, 3, 8, 32"]
    SKIP["Reject — does not consume quota"]
    NEXT["Move to next-oldest"]
    DONE["Category complete"]

    CAT --> FILT --> SORT --> LOOP
    LOOP -- no --> READ --> ROUND
    ROUND -- yes --> TAKE --> NEXT --> LOOP
    ROUND -- no --> SKIP --> NEXT
    LOOP -- yes --> DONE
```

### The 720-round rule

Only qualifications scored **out of 720** are comparable. Whether a round qualifies is
decided from the leading athlete's scorecard — **72 arrows, no face above ten** —
because nothing in the competition metadata reveals it.

Two competitions in the current data are rejected on that evidence, both confirmed
against the live website:

| Competition | Evidence | Effect |
| --- | --- | --- |
| Antalya 2025 World Cup stage 3 | Standings carry an `11` column; rank 1 shot 589 | Rejected for all categories |
| Madrid 2026 World Cup stage 4 | Compound ran a single 36-arrow distance (358/360) | Rejected **for compound only** |

The `Format` field is useless here — it reports the same `FmtId` for Madrid 2026
compound as for every normal compound 720 round, and is `null` for Antalya 2025.

> **Validity is per category, not per competition.** Madrid 2026 recurve ran a normal
> 720 and is kept. A rejected competition does **not** consume the quota; the walk
> continues to the next-oldest until the count is met.

### Why ranks 1, 3, 8 and 32

| Rank | Represents | Rating anchor |
| --- | --- | --- |
| 1 | The best qualification score in the world | 100 |
| 3 | Third — the podium | 90 |
| 8 | Eighth — the quarter-final line | 75 |
| 32 | The cut for the last 32 — the boundary of the elite field | 50 |

Ranks 1–3 define the top of the scale in fine gradations; rank 32 is a meaningful
competitive threshold (making the round of 32) far enough down to anchor the rest of
the scale without being arbitrary.

### The three measures

For each category and each rank, over the collected scores. This is the world benchmark table,
which deliberately keeps these definitions (a small sample per position, so no trimming and
no window); an athlete's own measures, which differ, are under *The metrics* below. The
letters `P`, `A` and `F` are storage codes and did not change when the measures were renamed:

| Measure | Formula | Meaning |
| --- | --- | --- |
| **Peak (P)** | mean of the best 4 | What the position is worth when the field is strongest |
| **Consistency (A)** | mean of all | The typical value of the position |
| **Form (F)** | mean of the latest 4 by competition date | What the position is worth now |

Where fewer scores exist than the window, the mean is taken over what exists and the
sample is flagged as short in the `Sample Detail` sheet.

### Output shape

`Benchmarks_Generated.xlsx` `Sheet1`: 12 category rows × 13 columns —
`Benchmark`, then `P(100) P(90) P(75) P(50) A(100) … F(50)`. The number in brackets is the
rating the score earns; the rank behind it is in the table above.

Current values (excerpt):

| Benchmark | P(100) | P(90) | P(75) | P(50) |
| --- | --- | --- | --- | --- |
| Recurve Men(21 or above) | 699.00 | 691.75 | 683.00 | 671.00 |
| Recurve Women(21 or above) | 691.00 | 682.25 | 672.50 | 654.25 |
| Compound Men(21 or above) | 716.50 | 714.25 | 711.25 | 702.75 |
| Compound Women(21 or above) | 712.75 | 708.50 | 703.75 | 691.75 |

> Senior compound has no Olympic source — compound is not an Olympic event — so those
> categories draw on 17 competitions rather than 20. This is reported as an explained
> shortfall, not an error.

---

## 9. Performance analysis

### The three workbooks

Athletes are split by the **distance they shot**, which the datasets already record.
That keeps every score in one workbook comparable.

| Workbook | Categories | Athletes |
| --- | --- | --- |
| 70m Performance Analysis | Recurve Senior + Junior | 916 |
| 60m Performance Analysis | Recurve Sub Junior | 576 |
| 50m Performance Analysis | All Compound | 1,176 |

An archer who shoots two distances appears in two workbooks, each time with only that
distance's scores. Averaging 60m and 70m together would produce a number describing no
real round.

### Building one athlete's history

```mermaid
flowchart TD
    N["National rows"] --> F["Filter: valid id, date,<br/>level, event, distance"]
    I["International rows"] --> F
    F --> X["Drop non-person names<br/>(excluded_names.csv)"]
    X --> D["Remove exactly repeated rows"]
    D --> G["Group by athlete +<br/>competition + level + distance"]
    G --> AVG["Average rounds 1-3<br/>into one score"]
    AVG --> T{"Score &ge; 400?"}
    T -- no --> DROP["Exclude, report as<br/>a retirement"]
    T -- yes --> H["Athlete history,<br/>newest competition first"]
```

**A competition is identified by name + date + age level.** One tournament routinely
runs Senior and Junior events on the same days, and an archer can enter both with
different scores — 724 such athlete-entries exist. Columns are tagged `(S)`, `(J)`
or `(SJ)`.

**Rounds are averaged.** Multi-round selection trials publish two or three
qualification rounds per athlete; the athlete's score for that competition is their
mean. 11 of 34 national competitions are multi-round.

**Round one is often published twice** — once in the qualification table and again as
the first group of the multi-round table. Exactly repeated rows are collapsed; 77 were
removed. Left in, they weight one round double.

### The metrics

For an athlete's scores ordered newest-first:

```
Peak Score        = mean(best N scores)                        N = 8 senior, 6 under-21, 4 under-18
Consistency Score = mean(scores left after dropping the highest and lowest 10%)
Form Score        = mean(best M scores in the last 365 days)   M = 4 senior and under-21, 3 under-18
```

These are the rating model v2 (2026-09-29); the numbers live in `RatingModel` in
`analysis/scoring.py`, which is the source of truth if this page and the code ever
disagree. Nothing is dropped from Consistency below 10 scores, since a tenth of fewer than
ten scores rounds down to none. Consistency is left blank, not shown as zero, unless 4
scores survive the trim (3 for under-18), and the Form Score is left blank when the archer
has no score in the last 365 days. A blank measure is not counted as a zero: it is an
empty cell in the workbook, and the measures that do exist carry the rating between
them (see *Final Points*).

### Score → points: the scoring model

The benchmark table gives four `(score, points)` anchors per category. The brief asks
for a continuous model through them rather than four buckets.

**Piecewise-linear interpolation** is used, deliberately not a spline:

- it hits every anchor exactly;
- it is **monotone by construction** — points can never fall as score rises;
- it **does not invent shape**. Three anchors sit within ~10 points of each other while
  the fourth is 30+ away. A cubic through that spacing would bend the long 90-to-50
  stretch to satisfy the clustered top, making a mid-field archer's rating depend on
  the gap between first and third at a World Championship — not a real relationship;
- it is **auditable** — anyone can verify a number with a ruler.

```mermaid
flowchart LR
    A["score ≥ P(100)"] --> A1["100 — capped"]
    B["P(90) … P(100)"] --> B1["linear 90 → 100"]
    C["P(75) … P(90)"] --> C1["linear 75 → 90"]
    D["P(50) … P(75)"] --> D1["linear 50 → 75"]
    E["score &lt; P(50)"] --> E1["tail model"]
```

**Below the 50 anchor** the brief's phrase *"continue decreasing smoothly toward 0"*
admits several readings. All three are implemented and selectable with `--tail-model`:

| Model | Behaviour | Effect on real data |
| --- | --- | --- |
| `floor-below` **(default, v2)** | Points reach 0 at 50 points of score below the 50 anchor, and rise in a straight line from there to the anchor | Among archers who have each measure: exactly 0 on Peak 23.0%, Form 15.0%, Consistency 4.0% (Consistency is absent for 58% of archers, so the weak, sparse archers who would reach 0 never get one); 44–49% of each measure falls in the 0–50 band. Final Points: 20.0% at 0 (28.0% at 70m, the like-for-like figure against `extend`'s 40.5%; 4.4% among ranked archers), 49.1% in the band, 30.9% at or above world #32 (measured 2026-10-01; an earlier "19% / 50%" came from probing the old Average score and was wrong for any v2 measure) |
| `to-zero` (v1's default) | Straight line from the 50 anchor to the origin | Every athlete stays ranked, but a score far below the benchmark still earns a modest-looking rating |
| `extend` | Continues the lowest segment's gradient, floored at zero | **40.5% of 70m athletes score exactly 0** |

The 50 anchor is a world top-32 score. Under `extend`, the gradient — about 3 rating
points per point of score — runs out within 20–30 points of the anchor, tying a large
fraction of the domestic field at zero and destroying ranking. `to-zero` keeps everyone
ranked but hands a score fifty below a world top-32 round a rating of about 46 (46.3 for
Recurve Men, whose 50 anchor is 671; the figure varies a little by category because the
anchor does), which the operator judged to be nothing rather than a modest achievement. `floor-below`
keeps the sub-benchmark field ranked where it is meaningful to rank it and lets scores
far below the benchmark fall to zero. Above the 100 anchor points are capped at 100.

### Final Points

```
Final Points = (0.35 x Peak Points + 0.25 x Consistency Points + 0.40 x Form Points)
               / (the weights of the measures that exist)
```

A weighted blend, with Form weighted most. The blend is **renormalised over whichever measures are present**: an archer with too
few scores for Consistency is rated on Peak and Form at 0.35 and 0.40 rescaled to sum to
one, not on a Consistency of zero and not on a stand-in value. Final Points is blank only
when no measure exists. (Model v1 weighted the three equally; the weights are part of
`RatingModel`.) Rows are sorted by Final Points descending, so the workbook is readable
without sorting it.

### Age category and benchmark selection

`Category` is the athlete's own age category, by World Archery's calendar-year rule: U-18
up to and including the year of the 17th birthday, U-21 up to and including the year of
the 20th, `21 or above` after. It is fixed for the whole calendar year and changes on
1 January, not on a birthday, so an archer who turns 21 in November is a senior from the
1 January before. The `Age` column is still the true completed age, so a row reading
age 20, `21 or above` is correct.

The **benchmark row** is not simply that category, because a benchmark is only
meaningful against scores shot over the same distance. The recurve `U-18` benchmark is
built from Youth Championship U18 results, which are shot at **60m**.

| Workbook | Benchmark category |
| --- | --- |
| 60m | always `U-18` — the only recurve category shot at 60m |
| 70m | `U-21` for a U-21 archer, otherwise `21 or above`. A U-18 archer shooting 70m is measured against the U-21 70m benchmark |
| 50m | the age category unchanged — all compound is shot at 50m |

Categories are current but competitions are historical, so an archer who shot sub junior
events in 2024 may be `U-21` today. Many athletes in the 70m and 60m files fall into this
case; each is noted in the `Athlete Report` sheet.

### Output columns

| # | Column | Notes |
| --- | --- | --- |
| 1–8 | `PlayerName`, `AAI ID`, `DOB`, `Age`, `Category`, `Gender`, `State/Unit`, `Event` | Identity |
| 9 | `Compcount` | Competitions with a score |
| 10–13 | `Final Points`, `Peak Points`, `Form Points`, `Consistency Points` | 2 decimals; blank where the measure is absent |
| 14–16 | `Consistency Score`, `Peak Score`, `Form Score` | Whole numbers; blank where the measure is absent |
| 17+ | One column per competition | `Name(S)_DD Mon YYYY`, newest first; `0` = did not enter |

> Competition cells are rounded to whole numbers for display while metrics use full
> precision, so hand-recomputation from the sheet can drift slightly. The
> `Athlete Report` sheet carries the full-precision scores for exact auditing.

### 9.5 Elimination (match-play) data

Qualification says how well an archer shoots. Elimination says how well they compete.
Both are read from the same PDF in the same run, and written to separate workbooks
because they are different shapes: a qualification row is one archer's round score,
an elimination row is a contest between two archers.

#### How a bracket is read

A bracket is drawn as columns across the page — the first round on the left, each
later round one column to the right — and the text layer reads *across* those columns,
so one visual line carries fragments of three or four different rounds. Nothing can be
read until each fragment is given back to its column.

```mermaid
flowchart TD
    A["Page of a document"] --> B{"Does a line name<br/>two or more rounds?"}
    B -- no --> S["Not a bracket page"]
    B -- yes --> C["Round labels give the columns"]
    C --> D["Split each line into fragments,<br/>one per column"]
    D --> E["Join wrapped lines into entries<br/>(name, unit, seed, score)"]
    E --> F["Pair the entries of each column"]
    F --> G{"Even number<br/>of archers?"}
    G -- no --> Q["STOP · ask about this page,<br/>with a picture of it"]
    G -- yes --> H["Decide the winner"]
    H --> I["Match rows + final placings"]
```

The round labels are the key. They are printed *over* the columns they name, so a
fragment belongs to the column whose label falls inside its horizontal span. Two
alternatives were tried and rejected: header column positions lose the last column of
every bracket (it has only a label, no `T.No` or `Score` heading), and clustering the
name positions puts scores one round too far right, because a column's score sits
nearer the *next* column's names than its own.

#### How the winner is decided

In order, stopping at the first that answers:

| # | Evidence | Why it comes where it does |
| --- | --- | --- |
| 1 | The name reprinted in the next column | The document's own statement of the result. It survives a missing score, a walkover and a shoot-off |
| 2 | A star on one score (`149(10*)`) | The only mark that separates two equal scores |
| 3 | One archer marked `DNS`/`AB` | A walkover: the opponent advances unbeaten |
| 4 | The higher score | Decides an ordinary match |
| 5 | The higher shoot-off arrow | `5(10)` beats `5(9)`. An `X` against a `10` is *not* decided here — X wins on closeness to centre, which the numbers cannot express, so that match falls to the star or to the advance |

Where two of these disagree, the bracket's own advance is kept and the disagreement is
written into the row's `Remarks`. Nothing is silently reconciled.

#### Where an AAI id comes from

A bracket prints a name and a unit and no identifier, so the id is looked up in three
places, narrowest field first:

| # | Source | Field searched |
| --- | --- | --- |
| 1 | The qualification table of the **same document**, same category | A few hundred archers who demonstrably shot this event — everyone in a bracket qualified for it |
| 2 | **Any other table in the same document** | Every AAI id printed anywhere in the PDF, including the entry list and the sections extraction skips as out of scope. A document with no qualification table still lists its archers somewhere |
| 3 | `Results/player_profile_master.xlsx` | The national roster, **narrowed to the bracket's bow style and gender first** — a compound women's bracket is matched against compound women only |

The document is preferred over the roster at every step, because a name that repeats
nationally usually appears once in one competition — which is what makes the roster's
name redundancy survivable. Measured on this corpus: a document with a qualification
table reaches **99%** identified, and one that is brackets from cover to cover
reaches **82%** on the roster alone.

Matching uses the same name rules as the rating engine (`utils/names.py`), so an id
assigned here agrees with the rest of the project by construction.

**A name matching more than one archer gets no id.** The roster has repeats — two
archers called Harsh Kumar, among others — and nothing in a bracket separates them.
The match is recorded by name and the ambiguity is listed in the document's Issues.

#### The two scoring systems

| | Recurve | Compound |
| --- | --- | --- |
| Scored by | Set points, first to 6 | Cumulative total, 15 arrows out of 150 |
| Typical row | `6-2`, `7-3` (a tied set gives one point each, so `7-3` over five sets is normal) | `149-147` |
| Shoot-off | `5,9*` or `5(9)*` — five set points each, decided by one arrow | `147(10*)` — tied total, decided by one arrow |

The `Scoring System` column is derived from the values actually printed rather than
from the bow style, so an analysis can tell the two scales apart before averaging
anything.

#### Columns of `Master_Results_Elimination.xlsx`

The `Matches` sheet is the agreed schema and nothing else:

```text
Comp_Name · Comp_Date · Venue · Gender · Event Distance · Event Level · Event Name
Round · aai-id1 · archer1 · aai-id2 · archer2 · score 1 · score 2
shoot-off · shoot-off archer1 · shoot-off archer2 · aai-winner · winner
```

**`Round` carries the half of the draw as well as the stage.** The main bracket reads
`R64`, `R32`, `R16`, `Quarter`, `Semi`, `Final`. A match in the classification bracket
says which places it decided instead — `3rd-4th` (the bronze match), `5th-6th`,
`7th-8th`, `9th-10th` and so on down the draw. Every other match in the losing half
reads `Lower bracket`: an earlier round there settles no pair of places, it only
narrows a range, so there is nothing more precise to say about it.

A national ranking tournament ranks every archer from 1 to 16, and **numbers its
matches straight through the draw** rather than restarting each round. Where that
numbering is present the round is read from it, because it is the only thing that can
tell apart the four matches an eight-archer draw prints in one column headed "Finals":

```text
16 archers   M#1-8 R16 · M#9-12 Quarter · M#17-18 Semi · M#25 Final
             M#26 3rd-4th · M#27 5th-6th · M#28 7th-8th … M#32 15th-16th
 8 archers   M#1-4 Quarter · M#5-6 Semi · M#9 Final
             M#10 3rd-4th · M#11 5th-6th · M#12 7th-8th
```

The pattern is recognised, never assumed: a championship's straight knockout restarts
its numbering every round, so the same number appears twice and the bracket falls back
to reading its column headings. What the page itself printed (`1/4 EL`, `SEMI FINAL`)
is kept as working detail either way.

**Only contested matches are written.** A bye is a line in the draw with nobody in it;
a walkover is an archer marked `DNS` or absent, whose opponent advanced without drawing
a bow. Neither was shot, and a row for either would put a win on a record for turning
up. Both are counted and reported in the run's Issues instead.

The extractor computes a further two dozen working columns — `Page`, `Remarks`,
`Decided By`, `seed1`/`seed2`, `unit1`/`unit2`, `Match Key`, `Round Label`,
`Round Order`, `Result Type` and the rest. They stay out of the master and appear in
the per-document workbook in `Results/Individual Excels/`, which is where a row is
checked against the PDF it came from.

**Archer 1 is the upper line of the bracket, not the winner.** Sorting by outcome
would make "how does this archer do as the lower seed" unanswerable; `winner` names
the result separately.

**A missing value is empty, never zero.** One competition prints its brackets with no
scores at all, and a zero would read as a shut-out.

#### Checking the count

The number of matches in a draw is not free to be anything, and the extractor checks
it per category:

| Draw shape | Matches | Where it is used |
| --- | --- | --- |
| Straight knockout | `A - 1` for `A` archers — every match eliminates one | Championships, selection trials |
| Full placement | `A ÷ 2 × rounds` — nobody goes home, so every archer plays one match per round | National ranking tournaments, where a 16-draw gives every archer 4 matches and 32 matches in total |

A count outside those bounds, or an archer appearing in more matches than the draw has
rounds, is reported as an issue on the document — that is the arithmetic double-check
on the extraction, independent of how the page was read.

`Set Scores` is present and empty. No document in this corpus prints a set-by-set or
end-by-end breakdown — brackets carry match totals only — and the column exists so
that a document which does print them needs no schema change.

#### What this makes answerable

Every metric below is arithmetic over these rows, with no second extraction:

| Question | How |
| --- | --- |
| Win/loss record, match win % | Count rows where `winner` is the athlete. Byes are already excluded, so the denominator is matches actually shot |
| Round reached | The best `Round` the athlete appears in — `Final` and `3rd-4th` are both medal matches, `5th-8th` is the lower half |
| Performance against seeds | The opponent's seed, from the working columns |
| Close matches, pressure performance | `score 1` against `score 2`, and the shoot-off columns |
| Shoot-off record | `shoot-off` = `Yes`, with the two arrow columns |
| Head-to-head | Group by `archer1` / `archer2` |
| Tournament progression | The `Round` sequence within one competition |
| Medal probability | `Round` = `Final` / `3rd-4th`, and the `Final Ranks` sheet, over several competitions |

---

## 10. Data relationships

```mermaid
erDiagram
    PLAYER_PROFILE ||--o{ NATIONAL_RESULT : "aai_member_id = AAI_ID"
    PLAYER_PROFILE ||--o{ INTERNATIONAL_RESULT : "aai_member_id = AAI_ID"
    PLAYER_ID_MAP ||--|| INTERNATIONAL_RESULT : "player_id = wa_player_id"
    NATIONAL_RESULT }o--|| COMPETITION : "Comp_Name + Comp_Date + Event Level"
    INTERNATIONAL_RESULT }o--|| COMPETITION : "Comp_Name + Comp_Date + Event Level"
    BENCHMARK ||--o{ PERFORMANCE_ROW : "Event + Gender + Category"
    PERFORMANCE_ROW }o--|| PLAYER_PROFILE : "AAI ID"
    PERFORMANCE_ROW ||--o{ COMPETITION : "one column each"

    PLAYER_PROFILE {
        string aai_member_id PK
        string player_name
        date   dob
        string gender
        string state_association
    }
    NATIONAL_RESULT {
        string AAI_ID FK
        string Comp_Name
        string Comp_Date
        string Event_Level
        string Event_Name
        string Event_Distance
        int    Round
        int    Total
    }
    INTERNATIONAL_RESULT {
        string AAI_ID FK
        int    wa_competition_id
        string wa_player_id FK
        string record_type
        int    Total
    }
    PLAYER_ID_MAP {
        string player_id PK
        string aai_id FK
    }
    COMPETITION {
        string name
        date   day
        string level
    }
    BENCHMARK {
        string Benchmark PK
        float  P_100
        float  P_50
        float  A_100
        float  F_50
    }
    PERFORMANCE_ROW {
        string AAI_ID PK
        string distance PK
        int    Compcount
        float  Final_Points
    }
```

### Join keys and their pitfalls

| Join | Key | Pitfall |
| --- | --- | --- |
| Results → Profile | `AAI_ID` = `aai_member_id` | 68 athletes have no profile row; name fallback covers 9 |
| Name fallback | Normalised full name | Only used when the name is **unique** in the roster (617 names are ambiguous) |
| International → AAI | via `player_id_map.xlsx` | Already applied; the raw `wa_player_id` is retained |
| Result → Competition | name + date + **level** | Level is essential — see §9 |
| Athlete → Benchmark | Event + Gender + **distance-constrained** category | Not the raw age category |

> **Spelling differs between files.** The profile spells one athlete
> "Parth Sushant Sa**u**nkhe" while the master has "Sa**l**unkhe". A name-based lookup
> reporting "not in profile" is not proof of absence.

---

## 11. Execution guide

### Setup

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt
```

### Execution order

```mermaid
flowchart LR
    S1["1 · main.py<br/>extract PDFs"] --> S2["2 · scrape_international.py<br/>Indian results"]
    S2 --> S3["3 · build_benchmarks.py<br/>Phase 1"]
    S3 --> S4["4 · build_performance_analysis.py<br/>Phase 2"]
    S3 -.-> V1["validate_benchmarks.py"]
    S4 -.-> V2["validate_performance.py"]
```

Steps 1 and 2 are independent of each other. Step 3 depends on neither — it reads
World Archery directly. Step 4 depends on 1, 2 and 3.

### Commands and runtimes

| Step | Command | Runtime | Produces |
| --- | --- | --- | --- |
| 1 | `python main.py --all` | Minutes per document; OCR is far slower | National master, individual workbooks |
| 2 | `python scrape_international.py` | ~1–2 min for a 2-year window | International master |
| 3 | `python build_benchmarks.py` | **~4–5 min** (≈133 s of that is the archive fetch) | Benchmark table + raw data |
| 3b | `python build_benchmarks.py --from-cache` | < 5 s, no network | Same, rebuilt from cache |
| 4 | `python build_performance_analysis.py` | ~30 s | Three performance workbooks |
| — | `python validate_benchmarks.py` | < 5 s | Pass/fail report |
| — | `python validate_performance.py` | ~20 s | Pass/fail report |
| — | `python validate_eliminations.py` | < 5 s | Pass/fail report on the elimination master |
| — | `python validate_eliminations.py --deep` | ~8 min | The same, plus a re-read of every PDF to prove no bracket page was missed |
| — | `python -m pytest tests/ -q` | ~5 s | 247 tests |

### Full CLI reference

**`main.py`**

| Flag | Effect |
| --- | --- |
| *(none)* | Asks how many waiting files to process, then picks that many at random |
| `--all` | Process everything without prompting |
| `--status` | Show pending work and open questions; process nothing |
| `--dry-run` | Report what would happen; write and move nothing |
| `--interactive` | Answer clarification questions on the console |
| `--file "Ambaji"` | Process only matching documents |
| `--limit 3` | Process three documents, drawn at random |
| `--in-order` | With `--limit`, take the first N in name order |
| `--no-move` | Succeed without moving files |
| `--reprocess` | Ignore the ledger and process again |

**`build_benchmarks.py`**

| Flag | Effect |
| --- | --- |
| `--from-cache` | Recompute offline from the last collection |
| `--categories RM,RW` | Restrict to some categories |
| `--dry-run` | Report only |

**`build_performance_analysis.py`**

| Flag | Effect |
| --- | --- |
| `--min-score N` | Exclusion threshold (default 400; `0` keeps everything) |
| `--tail-model floor-below\|to-zero\|extend` | Sub-benchmark curve (default: the selected rating model's - `floor-below` for v2, `to-zero` for v1) |
| `--split-conflicting-ids` | Split AAI ids naming two archers |
| `--as-of YYYY-MM-DD` | Compute ages at a given date |
| `--dry-run` | Report only |

**Exit codes:** `0` clean · `1` work outstanding or failures · `2` startup failed,
run aborted, or an output file was locked.

---

## 12. Updating the system

### Adding new national PDFs

```mermaid
flowchart LR
    A["Drop PDFs into<br/>Results/Incomplete/"] --> B["python main.py --status"]
    B --> C["python main.py --all"]
    C --> D{"Questions raised?"}
    D -- yes --> E["python main.py --interactive"]
    D -- no --> F["Originals move to Complete/"]
    E --> F
    F --> G["python build_performance_analysis.py"]
```

Automatic: duplicate detection by content hash, individual workbook, master append,
move on success. Manual: answering clarification questions about ambiguous headings.

### Scraping new international competitions

```bash
python scrape_international.py --years 2
```

Resumable — every row carries its competition id, so an interrupted run skips what it
already has. New World Archery player ids need mapping:

```bash
python map_player_ids.py
```

### Regenerating benchmarks

```bash
python build_benchmarks.py
```

Fully automatic. New competitions enter the window and the oldest drop out. The 720
check applies itself. **Nothing needs hardcoding** — that is the design requirement.

### Regenerating performance files

```bash
python build_performance_analysis.py
```

Reads whatever is currently in the four inputs. Always run after any of them changes.

### What is automatic vs. manual

| Automatic | Manual |
| --- | --- |
| Duplicate detection, resume, backups | Answering ambiguous-heading questions |
| Competition selection and 720 validation | Supplying correct AAI ids for conflicts |
| Input file discovery | Deciding a "different archer" vs. a misspelling |
| Benchmark and rating recalculation | Closing Excel before a rerun |

---

## 13. Configuration

Everything lives in `config.py`. Environment overrides use the `DOCEX_` prefix.

### `PathConfig`

| Setting | Default |
| --- | --- |
| `incomplete_dir` | `Results/Incomplete` |
| `complete_dir` | `Results/Complete` |
| `individual_excel_dir` | `Results/Individual Excels` |
| `master_excel_path` | `Results/Master_Results.xlsx` |
| `logs_dir`, `run_logs_dir`, `state_dir` | `Logs/`, `Logs/runs`, `Logs/state` |

### `ExtractionConfig`

| Setting | Default | Meaning |
| --- | --- | --- |
| `supported_extensions` | `{".pdf"}` | Add `.docx`/`.xlsx` once a loader is registered |
| `confidence_threshold` | `0.80` | At or above, accepted silently |
| `confidence_floor` | `0.30` | Below, a hard failure rather than a question |
| `min_text_chars` | `200` | Less means "not machine readable" |
| `min_text_page_ratio` | `0.5` | Guards the scanned-document-with-a-text-cover case |
| `enable_ocr` | `True` | OCR is a fallback, never the first choice |
| `ocr_dpi` | `200` | Higher is slower but reads small print better |
| `max_pages`, `max_file_size_mb` | `5000`, `200.0` | Pathological-file guards |
| `interactive` | `False` | Batch runs defer questions |

### `ExcelConfig`

| Setting | Default | Meaning |
| --- | --- | --- |
| `master_sheet_name` | `Master` | |
| `provenance_columns` | 7 columns | Prepended to every master row |
| `max_master_rows` | `1,000,000` | Stop short of Excel's limit with a clear error |
| `max_output_stem_length` | `90` | Source names reach 200+ chars; guards `MAX_PATH` |

### `BehaviourConfig`

| Setting | Default |
| --- | --- |
| `dry_run` | `False` |
| `move_on_success` | `True` |
| `skip_duplicates` | `True` |
| `continue_on_error` | `True` |
| `consecutive_error_limit` | `25` |
| `sort_files` | `True` |

### `RatingConfig`

| Setting | Default | Meaning |
| --- | --- | --- |
| `model_key` | `v2` | Which rating model the analysis uses: `v1` or `v2` |

The environment override is `DOCEX_RATING_MODEL`; valid values are `v1` and `v2`, and the default is `v2`. `analysis.scoring.current_model()` resolves it.

`v2` is the model approved on 2026-09-29: Peak is the best 8/6/4 results by age category; Consistency is a 10% trimmed mean, absent below 4 surviving results (3 at U-18); Form is the best 4/4/3 within 365 days; Final Points weights 0.35/0.25/0.40, renormalised; points reach 0 at 50 of score below the world #32 anchor. `v1` is the model before it, kept so the change can be reverted without a code change.

**Reverting to the old model**

1. Set `DOCEX_RATING_MODEL=v1`.
2. Rebuild all three workbooks: `python build_performance_analysis.py`.
3. Republish: `python -m webapp_publisher`.
4. Do **not** run `validate_performance.py`. It is a deliberate independent reimplementation of v2 only and will fail against a v1 workbook by design.

A revert deliberately does **not** undo two things:

- the calendar-year age rule (spec D7), which decides an archer's age category and is not behind the switch;
- the Peak and Consistency renames (spec D2, formerly Potential and Average), which apply to both models.

### Phase-specific rules

| Location | Governs |
| --- | --- |
| `benchmarks/rules.py` | Sources, competition counts, ranks, anchors, category order |
| `analysis/merge.py` | `MIN_PLAUSIBLE_SCORE = 400.0` |
| `analysis/scoring.py` | The `RatingModel` objects (`V1`, `V2`), `current_model()` which selects one, and the tail models |
| `analysis/categories.py` | Distance groups and supported categories |

---

## 14. Error handling

### Common errors

| Symptom | Cause | Fix |
| --- | --- | --- |
| `PermissionError` / `LOCKED <file>` | Workbook open in Excel | Close it and re-run. Phase 2 reports and continues with the others |
| `Could not find these inputs: …` | An input renamed, or missing expected columns | Check the header row; discovery matches on **columns as well as filename** |
| `ConnectionError: Could not fetch …` | Network, or a slow archive endpoint | Re-run; the client retries 3× with backoff. `--from-cache` avoids the network entirely |
| `Competition feed did not advance past page N` | The API ignored the page parameter | A bug guard, not a transient fault — see §5.6 |
| `UnreadableDocumentError` | Scanned PDF, OCR also failed | Check the PDF opens; consider raising `ocr_dpi` |
| `ClarificationRequired` | Ambiguous event heading | `python main.py --interactive` |
| Athlete missing from an output | Filtered by a threshold or exclusion | Check `Excluded Scores` and `ID Conflicts` sheets |
| Benchmark cell blank | No scores collected for that category/rank | Check `Sample Detail` and the run's shortfall report |

### The logging system

```mermaid
flowchart LR
    CODE["Any module<br/>get_logger(__name__)"] --> H["Human sink<br/>Logs/extraction.log<br/>rotating, 10 MB x 10"]
    CODE --> J["Machine sink<br/>Logs/runs/&lt;run_id&gt;.jsonl<br/>one file per run"]
    H --> R["Read during a run"]
    J --> F["Filter and grep at scale"]
```

Every record carries a `run_id` and the file being processed, propagated with
`contextvars`, so one document's story can be pulled from an interleaved log with a
single filter.

### Recovery and resume

| Mechanism | Where | Behaviour |
| --- | --- | --- |
| Processing ledger | `Logs/state/processing_ledger.jsonl` | Content-hash keyed; a succeeded document is never reprocessed |
| Clarification store | `Logs/state/clarification_answers.json` | An answered question is never asked twice |
| Benchmark cache | `Logs/state/benchmark_dataset.json` | `--from-cache` rebuilds with no network |
| Scraper resume | The international workbook itself | Competition ids already present are skipped |
| Automatic backups | `Results/*.before-*.xlsx` | Written before any destructive maintenance edit |
| Master file lock | `.lock` beside the workbook | Prevents two processes corrupting the master |

**To force reprocessing:** `python main.py --reprocess`, or delete the relevant ledger
lines.

---

## 15. Validation procedures

Two independent validators exist. Both deliberately **re-derive results from the raw
data rather than importing the pipeline's own logic** — sharing code would only prove
that the code agrees with itself.

### `validate_benchmarks.py`

| # | Check |
| --- | --- |
| 1 | Every score belongs to one of the twelve categories |
| 2 | Only ranks 1, 3, 8, 32 collected |
| 3 | Every score within a 720 round |
| 4 | Every competition carries a wanted source tag |
| 5 | Each category met its quota, or the shortfall is explained |
| 6 | No rejected competition contributed a score |
| 7 | All 144 benchmark values recompute exactly |
| 8 | Scores decrease as finishing position worsens |
| 9 | Workbook headers and rows match the template |

### `validate_performance.py`

| # | Check |
| --- | --- |
| 1 | Every athlete appears exactly once per workbook |
| 2 | Competition columns unique and ordered newest first |
| 3 | Competition cells match the raw datasets, including round averaging |
| 4 | Category follows the calendar-year rule from the date of birth |
| 5 | Peak = best N (8 / 6 / 4 by age category), Consistency = trimmed mean (blank below 4 surviving scores, 3 for under-18), Form = best M of the last 365 days (4 / 4 / 3, blank when the window is empty); an absent measure is an empty cell, never a zero |
| 6 | Benchmark points reproduce the interpolation, including the cap at 100 and the floor-below tail |
| 7 | Final Points is the weighted blend (0.35 / 0.25 / 0.40) of the point columns that exist, renormalised, and blank only when none does |

### Manual validation checklist

**After extraction**

- [ ] `python main.py --status` shows no unexpected pending files
- [ ] Open two or three `Individual Excels` workbooks and compare against the PDF
- [ ] Check the `Issues` sheet of any document that raised warnings
- [ ] Confirm master row count grew by roughly what you expect

**After scraping**

- [ ] Summary shows no failures
- [ ] Spot-check one competition against `worldarchery.sport`
- [ ] Run `map_player_ids.py` if new athletes appeared

**After benchmark generation**

- [ ] `python validate_benchmarks.py` — all checks pass
- [ ] Review the rejected-competition list; each rejection should be explicable
- [ ] Spot-check ≥5 competitions on the live site at
      `/competition/<id>/<slug>/results#!/qualification/<CODE>/individual`

**After performance analysis**

- [ ] `python validate_performance.py` — all checks pass
- [ ] Review `ID Conflicts` on each workbook and resolve genuine collisions
- [ ] Review `Excluded Scores` for anything wrongly dropped
- [ ] Trace one athlete by hand: history → P/A/F → points → Final Points

---

## 16. Future improvements

> Everything in §1–15 is **implemented and working today**. This section is a roadmap
> of things that are **not built**.

### Not implemented — high value

| Idea | Why it would help | Difficulty |
| --- | --- | --- |
| **Incremental performance rebuild** | Phase 2 reprocesses all 15k rows each run; only changed competitions need re-reading | Medium |
| **Athlete identity resolution** | 20 residual id conflicts still need human input; a proper record-linkage pass would cut this | Medium |
| **Trend and trajectory metrics** | Form vs. Peak over time shows who is improving, which a single snapshot cannot | Low |
| **Head-to-head and peer comparison** | Rank an athlete within their state, category or squad | Low |

### Not implemented — infrastructure

| Idea | Notes |
| --- | --- |
| **Database backend** | SQLite would remove Excel locking entirely and make queries trivial. The workbook layer is already isolated behind writer modules |
| **Dashboard** | The three workbooks are the natural data source for a Streamlit or Power BI front end |
| **Automated scheduling** | A weekly scraper + rebuild is a cron job away; all commands are non-interactive with the right flags |
| **CI/CD pipeline** | The 136-test suite is fully offline and would run unchanged in CI |
| **API layer** | Expose ratings to a team-selection tool |
| **Cloud deployment** | Only meaningful after a database backend |

### Not implemented — analytical

| Idea | Caution |
| --- | --- |
| **AI-generated athlete insights** | Would need careful grounding; a rating is defensible, a generated narrative is not |
| **Predictive selection modelling** | Requires outcome data the system does not currently hold (match results, not just qualification) |
| **Weather and venue adjustment** | Not captured in the source documents at all |

### Deliberately not planned

| Not doing | Reason |
| --- | --- |
| Parsing elimination brackets | The benchmark and rating model is qualification-based by design |
| Scraping the HTML site | The JSON API is the same data without the fragility |
| Auto-merging conflicting AAI ids | Demonstrably unsafe — see §10; human confirmation is required |

---

## 17. Developer notes

### Architecture principles

1. **One-way dependencies.** `processors → core ← extractors`. Neither side imports
   the other.
2. **Configuration in one place.** No module hard-codes a path or a threshold.
3. **Fail loudly, never silently.** An empty result is never treated as success. Where
   the system cannot be certain, it asks or reports — it does not guess.
4. **Provenance everywhere.** Every value traces to a document, page and strategy;
   every derived number traces to its inputs.
5. **Validators independent of the code they validate.** Otherwise they prove nothing.
6. **Data rules in data files.** Corrections and exclusions live in CSVs, not code.

### Coding conventions

| Convention | Detail |
| --- | --- |
| `from __future__ import annotations` | Every module |
| Type hints | On all public functions |
| Dataclasses | `frozen=True, slots=True` for value types |
| Docstrings | Module docstrings explain *why*, not just *what* |
| Logging | `get_logger(__name__)`; never `print` inside library code |
| Errors | Raise from `core.errors`; never bare `Exception` |
| Comments | Explain non-obvious decisions and their evidence |

### Extension points

| To add… | Edit / create | Then |
| --- | --- | --- |
| A new file format | `extractors/loaders/<fmt>_loader.py` | Register in `LOADERS`; add the extension to `supported_extensions` |
| A new extraction field | `extractors/schema.py` | The engine picks it up; no pipeline change |
| A new validation rule | `extractors/validators.py` | Decorate with `@validator` |
| A new benchmark source | `benchmarks/rules.py` `SOURCES` | Nothing else changes |
| A new rank or anchor | `benchmarks/rules.py` `RANKS` / `RANK_ANCHORS` | Workbook columns widen automatically |
| A new performance metric | `analysis/scoring.py` `MEASURES` | Add the column in `analysis/workbook.py` |
| A new output distance | `analysis/categories.py` `DISTANCE_GROUPS` | The pipeline builds it |

### Where new features belong

```mermaid
flowchart TD
    Q{"What kind of change?"}
    Q -- "reading a document" --> E["extractors/"]
    Q -- "moving files or writing Excel" --> P["processors/"]
    Q -- "an external data source" --> S["scrapers/"]
    Q -- "what counts as world class" --> B["benchmarks/rules.py"]
    Q -- "how an athlete is rated" --> A["analysis/scoring.py"]
    Q -- "a path or threshold" --> C["config.py"]
    Q -- "a data correction" --> D["*.csv in the project root"]
```

### Maintenance practices

- Run `python -m pytest tests/ -q` before and after any change.
- Run the matching validator after regenerating any output.
- Never edit a master workbook by hand; use the maintenance scripts, which back up first.
- When adding a data correction, always `--dry-run` first.
- Keep module docstrings current — they carry the reasoning that comments cannot.

### Known technical debt

| Item | Impact | Where |
| --- | --- | --- |
| 20 unresolved AAI id conflicts | Small; reported, not silent | `ID Conflicts` sheets |
| 68 athletes with no profile row | Blank DOB/state; rated only where a Junior or Sub Junior entry gives a category | `Athlete Report` |
| Phase 2 reprocesses everything each run | ~30 s; acceptable today | `analysis/pipeline.py` |
| `Results/*.before-*.xlsx` accumulate | Disk only | `Results/` |
| Competition cells rounded for display | Hand-recomputation drifts slightly | `analysis/workbook.py` |

---

*Last updated: 2026-08-05 · Python 3.12.7 · 136 tests passing*

## Staff webapp (in progress)

A sign-in-only site for VBF staff: every Indian archer, their rating, their
numbers and every competition. Specs and plans are in `docs/superpowers/`.

Local development:

```bash
.venv/Scripts/python.exe -m webapp_publisher migrate   # the site's schemas, once
.venv/Scripts/python.exe -m webapp_publisher devenv    # local site role + webapp/.env
.venv/Scripts/python.exe -m webapp_publisher           # build the page documents
cd webapp && npm install && npm run dev:netlify        # http://localhost:8888
```

In development the sign-in code is printed in the server log, never emailed.

While the pages are being tested, sign-in is switched off on this machine:
`AUTH_MODE=off` in `webapp/.env` lets every page load without a code, and the
bar reads "Sign-in off · local testing". It works only under `netlify dev` and
fails every request anywhere else. Delete that line to bring sign-in back; it
must be gone before the site goes live.
Every number is computed by `webapp_publisher/`; the site only displays it.
