# System Architecture

**Technical architecture of the Archery Result Analysis pipeline.**

For an operational overview see [README.md](README.md); for how to run the system see
[USER_GUIDE.md](USER_GUIDE.md); for how to extend it see
[DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md).

---

## Contents

1. [Design goals](#1-design-goals)
2. [Layered architecture](#2-layered-architecture)
3. [Module dependency graph](#3-module-dependency-graph)
4. [Component responsibilities](#4-component-responsibilities)
5. [Sequence diagrams](#5-sequence-diagrams)
6. [State machines](#6-state-machines)
7. [Decision trees](#7-decision-trees)
8. [Data model](#8-data-model)
9. [Concurrency, locking and resume](#9-concurrency-locking-and-resume)
10. [Failure model](#10-failure-model)
11. [Performance characteristics](#11-performance-characteristics)
12. [Architectural decision record](#12-architectural-decision-record)

---

## 1. Design goals

| Goal | How the architecture serves it |
| --- | --- |
| **Correctness over convenience** | Empty output is never success; ambiguity stops and asks rather than guessing |
| **Auditability** | Every value carries provenance; every derived number has an independent validator |
| **Resumability** | Content-hash ledger, competition-id resume, JSON caches |
| **Change isolation** | Schema changes never touch the pipeline; pipeline changes never touch the schema |
| **No hidden constants** | Rules live in `config.py`, `benchmarks/rules.py` and root CSVs |
| **Offline testability** | All 136 tests run with no network and no real documents |

---

## 2. Layered architecture

```mermaid
flowchart TD
    subgraph L4["Layer 4 — Entry points (CLI)"]
        direction LR
        M["main.py"]
        SI["scrape_international.py"]
        BB["build_benchmarks.py"]
        BP["build_performance_analysis.py"]
        VB["validate_benchmarks.py"]
        VP["validate_performance.py"]
        MAINT["clean_master.py · fix_ids.py<br/>fix_athlete_ids.py · map_player_ids.py"]
    end

    subgraph L3["Layer 3 — Application"]
        PROC["processors/"]
        SCRP["scrapers/"]
        BENCH["benchmarks/"]
        ANAL["analysis/"]
    end

    subgraph L2["Layer 2 — Domain"]
        EXTR["extractors/"]
    end

    subgraph L1["Layer 1 — Foundation"]
        CORE["core/"]
        UTIL["utils/"]
        CFG["config.py"]
    end

    M --> PROC
    SI --> SCRP
    BB --> BENCH
    BP --> ANAL
    VB --> BENCH
    VP --> ANAL
    MAINT --> UTIL

    PROC --> EXTR
    PROC --> CORE
    BENCH --> SCRP
    ANAL --> CORE
    SCRP --> UTIL
    EXTR --> CORE
    CORE --> UTIL
    PROC --> CFG
    ANAL --> CFG
    BENCH --> CFG

    style L1 fill:#e8f4ea
    style L2 fill:#eef2fb
    style L3 fill:#fdf3e7
    style L4 fill:#f7eef7
```

### The dependency rule

> **A layer may depend downward, never upward, and never sideways within Layer 2–3
> across the extraction/processing boundary.**

Concretely:

| Allowed | Forbidden |
| --- | --- |
| `processors → core` | `processors → extractors.archery` internals |
| `extractors → core` | `extractors → processors` |
| `benchmarks → scrapers` | `scrapers → benchmarks` |
| `analysis → core.errors` | `analysis → processors` |
| anything → `utils`, `config` | `core → anything project-local except utils` |

This is what allows `extractors/schema.py` to be rewritten without a single change in
`processors/`, and vice versa.

---

## 3. Module dependency graph

```mermaid
flowchart LR
    subgraph Foundation
        cfg["config.py"]
        paths["utils/paths"]
        log["utils/logger"]
        help["utils/helpers"]
        names["utils/names"]
        models["core/models"]
        errors["core/errors"]
        reg["core/registry"]
    end

    subgraph Extraction
        loaders["loaders/base<br/>pdf_loader · ocr_loader"]
        schema["schema.py"]
        engine["extractor.py"]
        strat["strategies.py"]
        valid["validators.py"]
        arch["archery/*"]
        elim["archery/elimination/*<br/>rounds · tokens · columns<br/>bracket · reader · records · roster"]
    end

    subgraph Processing
        pipe["pipeline.py"]
        fp["file_processor.py"]
        xl["excel_writer.py"]
        led["ledger.py"]
        clar["clarification.py"]
        mov["mover.py"]
        scan["scanner.py"]
    end

    subgraph Scraping
        api["worldarchery/api"]
        cats["worldarchery/categories"]
        wscrape["worldarchery/scraper"]
    end

    subgraph Benchmarks
        brules["rules.py"]
        brounds["rounds.py"]
        bdisc["discovery.py"]
        bext["extraction.py"]
        bstat["statistics.py"]
        bwb["workbook.py"]
        bpipe["pipeline.py"]
        bcache["cache.py"]
    end

    subgraph Analysis
        asrc["sources.py"]
        arec["records.py"]
        amerge["merge.py"]
        aid["identity.py"]
        aprof["profiles.py"]
        acat["categories.py"]
        ascore["scoring.py"]
        awb["workbook.py"]
        apipe["pipeline.py"]
    end

    loaders --> models
    engine --> schema & strat & models
    arch --> loaders & models
    elim --> arch & models & names
    valid --> models

    pipe --> fp & scan & led & clar
    fp --> engine & valid & xl & mov
    xl --> paths & models

    wscrape --> api & cats & xl
    bdisc --> api & brules
    brounds --> api & brules
    bext --> brounds & brules & cats
    bpipe --> bdisc & bext & brules
    bwb --> brules & bstat
    bcache --> bpipe

    amerge --> arec & aid
    aprof --> arec
    acat --> cats
    apipe --> amerge & aprof & acat & ascore
    awb --> apipe & amerge
    asrc --> errors & arec

    cfg -.-> pipe & bpipe & apipe
    log -.-> pipe & bpipe & apipe
```

### Notable reuse

| Reused component | Reused by | Why it matters |
| --- | --- | --- |
| `scrapers/worldarchery/api.py` | `scraper.py`, `benchmarks/*` | One rate-limited, retrying client; one place to fix API quirks |
| `scrapers/worldarchery/categories.py` | scraper, `benchmarks/rules.py`, `analysis/categories.py` | One definition of the 12 in-scope categories |
| `processors/excel_writer.py` | extraction pipeline, international scraper, elimination masters | Every workbook is written by one writer, and the master writer takes a sheet name |
| `utils/names.py` | `analysis/identity.py`, `reporting/squad.py`, elimination id join | One definition of "are these two spellings the same archer" — a bracket name and a qualification row must agree, or a match is filed under the wrong athlete |
| `extractors/archery/headings.py` | qualification extractor, elimination reader | One reading of `SUB-JUNIOR RECURVE GIRLS`, so both datasets use identical category labels |
| `extractors/archery/layout.py` | qualification extractor, elimination reader | One line- and cell-clustering rule for both |
| `core/errors.py` | every layer | Uniform failure taxonomy |

---

## 4. Component responsibilities

| Component | Owns | Explicitly does **not** own |
| --- | --- | --- |
| `config.py` | Paths, thresholds, policy | Any logic |
| `core/models.py` | The extraction/processing contract | File or Excel knowledge |
| `core/registry.py` | Extension registration | Knowledge of what is registered |
| `extractors/loaders/` | Bytes → inspectable content | Meaning of the content |
| `extractors/archery/` | Meaning of AAI documents | Where results are written |
| `extractors/archery/elimination/` | Meaning of a bracket: who met whom, and who won | Which archer an id belongs to, beyond the document in hand |
| `processors/` | Files, Excel, ledger, questions | What a field means |
| `scrapers/worldarchery/` | The API contract | Benchmark or rating rules |
| `benchmarks/` | What "world class" means | Indian athlete data |
| `analysis/` | How an athlete is rated | How results were acquired |

---

## 5. Sequence diagrams

### 5.1 Extraction — one document

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant CLI as main.py
    participant PL as Pipeline
    participant SC as scanner
    participant LG as ledger
    participant FP as FileProcessor
    participant LD as Loader
    participant EX as ArcheryExtractor
    participant VA as ValidationEngine
    participant XW as ExcelWriters
    participant MV as FileMover

    Op->>CLI: python main.py --all
    CLI->>PL: run()
    PL->>SC: scan_directory(Incomplete)
    SC-->>PL: [paths]
    loop each document
        PL->>FP: process(path)
        FP->>FP: sha256_file(path)
        FP->>LG: has_succeeded(hash)?
        alt already done
            LG-->>FP: yes
            FP-->>PL: SKIPPED
        else new
            FP->>LD: load(path)
            LD-->>FP: LoadedDocument
            alt no text layer
                FP->>LD: OCR fallback
                LD-->>FP: LoadedDocument (OCR)
            end
            FP->>EX: extract(document)
            alt ambiguous heading
                EX-->>FP: ClarificationRequired
                FP->>LG: record(NEEDS_CLARIFICATION)
                FP-->>PL: left in place
            else parsed
                EX-->>FP: ExtractionResult
                FP->>VA: validate(result)
                VA-->>FP: issues
                FP->>XW: write individual + append master
                XW-->>FP: paths
                FP->>MV: move(path → Complete)
                FP->>LG: record(SUCCESS)
                FP-->>PL: ProcessingReport
            end
        end
    end
    PL-->>CLI: RunSummary
    CLI-->>Op: summary + exit code
```

### 5.2 Benchmark generation — one category

```mermaid
sequenceDiagram
    autonumber
    participant CLI as build_benchmarks.py
    participant BP as BenchmarkPipeline
    participant CC as CompetitionCatalogue
    participant API as WorldArcheryApi
    participant EX as extraction
    participant RD as rounds
    participant ST as statistics
    participant WB as workbook

    CLI->>BP: run(categories)
    BP->>CC: candidates(source, code)
    CC->>API: catalogue()  [once per run]
    API-->>CC: ~830 competitions
    CC-->>BP: candidates, newest first

    loop until N valid taken
        BP->>EX: extract_category(competition, category)
        EX->>API: qualification_block(compId, code)
        API-->>EX: standings
        EX->>RD: classify_round(...)
        RD->>API: arrows(compId, code, leaderId)
        API-->>RD: scorecard
        RD-->>EX: 72 arrows, max face 10?
        alt not a 720 round
            EX-->>BP: rejected (quota unchanged)
        else valid
            EX-->>BP: records for ranks 1,2,3,32
        end
    end

    BP-->>CLI: PipelineResult
    CLI->>ST: compute_benchmarks(records)
    ST-->>CLI: 12 categories x 4 ranks x 3 measures
    CLI->>WB: write both workbooks
```

### 5.3 Performance analysis — one run

```mermaid
sequenceDiagram
    autonumber
    participant CLI as build_performance_analysis.py
    participant SRC as sources
    participant MG as merge
    participant ID as identity
    participant PR as ProfileIndex
    participant PP as PerformancePipeline
    participant SC as scoring
    participant WB as workbook

    CLI->>SRC: resolve_sources(dirs)
    SRC-->>CLI: national, international, profiles, benchmarks
    CLI->>SRC: load_excluded_names / load_confirmed_aliases
    CLI->>PP: run(national, international)
    PP->>MG: merge_qualifications(...)
    MG->>MG: filter, drop non-persons, deduplicate
    MG->>ID: same_person(dominant, other)
    ID-->>MG: verdict per differing spelling
    MG->>MG: average rounds, apply threshold
    MG-->>PP: scores + competitions + conflicts

    loop each distance group
        loop each athlete
            PP->>PR: lookup(aai_id, name)
            PR-->>PP: PlayerProfile or None
            PP->>PP: age → category → benchmark row
            PP->>SC: compute_metrics(scores, rows)
            SC-->>PP: P/A/F + points
        end
    end
    PP-->>CLI: three WorkbookData
    CLI->>WB: write_workbook x3
```

---

## 6. State machines

### 6.1 Document lifecycle

```mermaid
stateDiagram-v2
    [*] --> Waiting: dropped into Incomplete/
    Waiting --> Hashed: scanner + sha256
    Hashed --> Skipped: ledger says succeeded
    Hashed --> Loading: new content
    Loading --> OcrFallback: no usable text layer
    OcrFallback --> Parsing
    Loading --> Parsing: text layer present
    Loading --> Unreadable: OCR also failed
    Parsing --> NeedsClarification: ambiguous heading
    Parsing --> Validating: parsed cleanly
    NeedsClarification --> Parsing: operator answers
    Validating --> Failed: blocking validation issue
    Validating --> Brackets: clean
    Brackets --> NeedsClarification: a bracket page will not read
    Brackets --> Writing: brackets read (or absent)
    Writing --> Moved: individual + both masters written
    Moved --> [*]: original in Complete/
    Unreadable --> [*]: stays in Incomplete/
    Failed --> [*]: stays in Incomplete/
    Skipped --> ToppedUp: brackets never read for this content
    ToppedUp --> Brackets
    Skipped --> [*]
```

**Invariant:** a document only leaves `Incomplete/` after its outputs are written.
Failure always leaves the original in place.

**Both halves or neither.** A document is finished when its qualification tables *and*
its brackets have been read. A bracket page that will not read leaves the whole
document in `Incomplete/` with a question naming the page — the same treatment an
ambiguous event heading gets, for the same reason.

**Topped up rather than reprocessed.** Content already in the ledger from before the
elimination phase existed is re-opened for its brackets alone: the qualification master
is not written again, so the identity corrections applied to it by hand survive.

### 6.2 Competition selection state (benchmarks)

```mermaid
stateDiagram-v2
    [*] --> Candidate: carries the source tag<br/>and ran this category
    Candidate --> Excluded: id in EXCLUDED_COMPETITION_IDS
    Candidate --> Reading: within quota
    Reading --> Rejected: not a 720 round
    Reading --> Rejected: no wanted ranks published
    Reading --> Accepted: valid + has ranks
    Rejected --> Candidate: next-oldest,<br/>quota unchanged
    Accepted --> [*]: quota decremented
    Excluded --> [*]
```

---

## 7. Decision trees

### 7.1 Is this qualification a standard 720 round?

```mermaid
flowchart TD
    A{"Standings published?"} -- no --> R1["REJECT<br/>no results"]
    A -- yes --> B["Fetch leader's scorecard"]
    B --> C{"Arrow faces present?"}
    C -- yes --> D{"Any face &gt; 10?"}
    D -- yes --> R2["REJECT<br/>different scoring system"]
    D -- no --> E{"Exactly 72 arrows?"}
    E -- no --> R3["REJECT<br/>wrong round length"]
    E -- yes --> ACC["ACCEPT"]
    C -- no --> F{"GoldHeader in<br/>X / 10+X / 10?"}
    F -- no --> R4["REJECT<br/>header names another system"]
    F -- yes --> G{"400 &lt; top score ≤ 720?"}
    G -- no --> R5["REJECT<br/>score out of range"]
    G -- yes --> ACC2["ACCEPT<br/>(fallback evidence)"]
```

### 7.2 Which benchmark row applies to an athlete?

```mermaid
flowchart TD
    A["Athlete in workbook D"] --> B{"D = 50m?"}
    B -- yes --> C["Category = age category<br/>(all compound is 50m)"]
    B -- no --> D{"D = 60m?"}
    D -- yes --> E["Category = U-18<br/>(only recurve category at 60m)"]
    D -- no --> F{"Category U-18 or U-21?"}
    F -- yes --> G["Category = U-21"]
    F -- no --> H["Category = 21 or above"]
    C --> I["Row = Event + Gender + Category"]
    E --> I
    G --> I
    H --> I
```

### 7.3 Are two spellings the same archer?

```mermaid
flowchart TD
    A["two names under one AAI id"] --> B{"identical after<br/>removing punctuation?"}
    B -- yes --> S["SAME"]
    B -- no --> C{"one contains<br/>the other?"}
    C -- yes --> S
    C -- no --> D{"whole-string similarity<br/>≥ 0.92?"}
    D -- yes --> S
    D -- no --> E["Compare token sets<br/>(order ignored)"]
    E --> F{"every part of the shorter<br/>name finds a partner?"}
    F -- yes --> S
    F -- no --> G{"listed in<br/>confirmed_aliases.csv?"}
    G -- yes --> S
    G -- no --> H["DIFFERENT<br/>→ report as conflict"]
```

> A part matches if it is equal, a prefix, an initial of the other, or ≥ 0.85 similar.
> The design errs towards **same**: a wrongly split athlete silently loses real
> results, while a wrongly merged one is caught by the conflict report.

---

## 8. Data model

### 8.1 Extraction contract (`core/models.py`)

```mermaid
classDiagram
    class FieldValue {
        +value: Any
        +confidence: float
        +source: FieldSource
        +is_missing() bool
        +is_confident(threshold) bool
    }
    class FieldSource {
        +page: int
        +locator: str
        +strategy: str
        +raw_text: str
        +describe() str
    }
    class ExtractedRecord {
        +record_type: str
        +fields: dict
        +min_confidence() float
        +to_row(columns) dict
    }
    class ExtractionResult {
        +records: list
        +document_fields: dict
        +issues: list
        +status: ExtractionStatus
        +blocking_issues() list
    }
    class ProcessingReport {
        +outcome: ProcessingOutcome
        +paths_written: list
        +summary_line() str
    }
    class RunSummary {
        +reports: list
        +exit_code() int
    }

    FieldValue --> FieldSource
    ExtractedRecord --> FieldValue
    ExtractionResult --> ExtractedRecord
    ProcessingReport --> ExtractionResult
    RunSummary --> ProcessingReport
```

### 8.2 Analysis value types

```mermaid
classDiagram
    class CompetitionKey {
        +name: str
        +day: date
        +level: str
    }
    class Competition {
        +key: CompetitionKey
        +display_name: str
        +source: str
        +header() str
    }
    class AthleteScore {
        +aai_id: str
        +distance: str
        +competition: CompetitionKey
        +score: float
        +rounds: int
    }
    class BenchmarkRow {
        +label: str
        +anchors: tuple
        +tail: str
    }
    class PerformanceMetrics {
        +peak: float
        +consistency: float
        +form: float
        +peak_points: float
        +consistency_points: float
        +form_points: float
        +final_points() float
    }
    class AthleteRow {
        +aai_id: str
        +category: str
        +metrics: PerformanceMetrics
        +scores_by_competition: dict
    }

    Competition --> CompetitionKey
    AthleteScore --> CompetitionKey
    AthleteRow --> PerformanceMetrics
    PerformanceMetrics ..> BenchmarkRow : scored against
```

### 8.3 The competition identity decision

| Candidate key | Verdict |
| --- | --- |
| name only | Collides across years |
| name + date | **Collapses Senior and Junior events on the same days** — loses 724 real entries |
| name + date + level | ✅ Used |
| name + date + level + distance | Redundant — distance is implied by event and level |

---

## 9. Concurrency, locking and resume

### Locking

```mermaid
flowchart LR
    A["Process A<br/>master append"] --> L{".lock file<br/>exclusive create"}
    B["Process B<br/>master append"] --> L
    L -- "acquired" --> W["Read, append, save"]
    L -- "held" --> R["Retry with backoff"]
    W --> U["Release lock"]
```

`processors/excel_writer.py` implements `_FileLock`, a minimal advisory lock built on
exclusive file creation, so two processes cannot corrupt the master workbook.

Excel itself takes an exclusive OS lock on any open workbook. Phase 2 catches
`PermissionError`, reports `LOCKED <file>`, continues with the remaining workbooks and
exits `2`.

### Resume mechanisms

| Phase | State | Granularity |
| --- | --- | --- |
| Extraction | `processing_ledger.jsonl` | Per document, by **content hash** |
| Extraction | `clarification_answers.json` | Per question |
| Scraping | The output workbook itself | Per competition id |
| Benchmarks | `benchmark_dataset.json` | Whole collection |
| Analysis | None — it is a pure function of its inputs | n/a |

Analysis is deliberately stateless: it reads four workbooks and writes three. Re-running
it is always safe and always correct.

---

## 10. Failure model

```mermaid
flowchart TD
    E["Exception"] --> A{"Descends from<br/>DocumentExtractionError?"}
    A -- yes --> B["Expected failure<br/>report, continue"]
    A -- no --> C["Unexpected — a bug<br/>log with traceback"]
    C --> D{"continue_on_error?"}
    D -- yes --> F["Next document"]
    D -- no --> G["Abort run"]
    F --> H{"consecutive_error_limit<br/>reached?"}
    H -- yes --> G
    H -- no --> F
```

### The taxonomy

| Class | Meaning | Typical response |
| --- | --- | --- |
| `ConfigurationError` | Settings or wiring invalid | Abort at startup |
| `UnsupportedDocumentError` | No loader for this type | Skip, report |
| `UnreadableDocumentError` | Opened but no usable content | Leave in place, report |
| `ExtractionError` | Extractor failed | Leave in place, report |
| `ValidationError` | Blocking rule failed | Leave in place, report |
| `ClarificationRequired` | Needs a human | Leave in place, record question |
| `MasterWorkbookError` | Master could not be written | Abort — data integrity risk |
| `FileMoveError` | Could not move the original | Report; outputs already written |

**Principle:** anything the system anticipated is a report. Anything it did not is a
bug and is logged with a traceback.

---

## 11. Performance characteristics

| Operation | Cost | Bound by |
| --- | --- | --- |
| PDF load (text layer) | ~1 s/page | pdfplumber |
| PDF load (OCR) | ~5–15 s/page | RapidOCR inference |
| `catalogue()` (~830 competitions) | **~133 s** | Server-side assembly |
| Single 100-row competition page | ~1.5 s | Network |
| `QUAIND` per competition/category | ~0.5 s | Network + 0.4 s politeness delay |
| Full benchmark collection | **~4–5 min** | ~230 API calls |
| Benchmark rebuild from cache | < 5 s | Local JSON |
| Performance analysis (28k input rows) | **~30 s** | openpyxl read |
| Test suite | ~2 s | — |

### Where the time goes in Phase 1

```mermaid
pie showData
    title Benchmark run (~270 s)
    "Archive fetch (catalogue)" : 133
    "Qualification standings" : 75
    "Scorecard checks (720 validation)" : 55
    "Statistics + workbooks" : 7
```

### Scaling notes

| Dimension | Current | Comfortable ceiling | Limit |
| --- | --- | --- | --- |
| Source PDFs | 43 | Thousands | Disk and time only |
| Master rows | 15,364 | ~500,000 | `max_master_rows` = 1,000,000 |
| Athletes rated | 2,668 | Tens of thousands | openpyxl memory |
| Competition columns | 111 | ~1,000 | Excel's 16,384-column limit |

---

## 12. Architectural decision record

| # | Decision | Alternatives rejected | Rationale |
| --- | --- | --- | --- |
| 1 | Excel files as the storage layer | SQLite, Postgres | Users open workbooks daily; a database would need a separate export step |
| 2 | Talk to the World Archery JSON API, not the HTML site | HTML scraping with CSS selectors | Same data, none of the fragility — no selectors, lazy loading or pagination widgets |
| 3 | Content-hash ledger, not filename | Filename or mtime | Renaming a PDF must not cause reprocessing; a re-added duplicate must be detected |
| 4 | Ask rather than infer on ambiguity | Best-guess heuristics | A wrong age category silently corrupts an entire event's rows |
| 5 | 720-round validation from arrow faces | Trust the `Format` field | `Format` reports the same `FmtId` for a 360 round; it is `null` for Antalya 2025 |
| 6 | Per-category round validity | Per-competition | Madrid 2026 ran a valid recurve 720 and an invalid compound 360 simultaneously |
| 7 | Piecewise-linear score→points | Monotone cubic (PCHIP) | Only 4 anchors, 3 clustered within 10 points; a cubic would let the top spacing distort the mid-field |
| 8 | `floor-below` tail by default (was `to-zero` until 2026-09-29) | `extend` (continue the gradient); `to-zero` | `extend` ties 27–40% of athletes at exactly 0, destroying ranking below world top-32; `to-zero` kept everyone ranked but rated a score far below world top-32 as a modest achievement, so points now reach 0 fifty points of score under the 50 anchor |
| 9 | Competition key includes age level | name + date | Otherwise 724 Senior/Junior double-entries collapse and lose scores |
| 10 | Report id conflicts, do not auto-split | Split on name difference | Most differing spellings are one person; auto-splitting would discard 427 legitimate rows |
| 11 | Validators re-derive from raw data | Reuse pipeline functions | Shared code proves only that the code agrees with itself |
| 12 | Corrections in CSV, not code | Hardcoded correction maps | Non-developers can extend them; changes are diffable and need no release |
| 13 | Split athletes by distance, not age | One combined workbook | Averaging 60m and 70m scores produces a number describing no real round |
| 14 | Benchmark follows distance, not raw age | Age category alone | The U-18 recurve benchmark is a 60m benchmark; comparing 70m scores to it is invalid |
| 15 | Elimination rows in their own master | One workbook with both | A qualification row is one archer's round; an elimination row is a contest between two. They share no columns beyond the competition, and every analysis reads one or the other |
| 16 | Bracket columns found from the round labels | Header column positions; clustering the name x-positions | The last column of a bracket has only its label, so header positions lose it; a column's score sits nearer the *next* column's names than its own, so clustering puts scores one round too far right |
| 17 | Winner taken from the next column first | Comparing the scores | The repeated name is the document's own statement of the result, and it survives a missing score, a walkover, and a shoot-off that the numbers cannot decide (X beats 10 on closeness, not on value) |
| 18 | One match record, not one per athlete | A row per athlete per match | Doubling every row then needs reconciling, and the opponent is what makes a result mean anything. Both sides carry a name, id and seed, so a per-athlete view is one melt away |
| 19 | Already-extracted documents topped up for brackets only | Full reprocess | The qualification master has had manual identity corrections applied; re-extracting would duplicate every row and bury that work |
| 20 | A page that will not read stops the document | Extract what parses, warn about the rest | A half-read bracket is indistinguishable from a complete one in a spreadsheet of nine thousand rows. The question names the file, the page and the problem, and carries a picture of the page |
| 21 | The elimination master carries the specified schema alone | Publishing every computed column | The working columns — page, remarks, seeds, how the winner was established — answer questions about the *extraction*, not about the archery. They stay on the record and appear in the per-document workbook, which is where a row is checked |
| 22 | `Round` names the places a classification match decided | A separate Main/Classification column | "3rd-4th" says both things at once, and a national ranking tournament — where every archer is ranked 1 to 16 and most matches are place deciders — reads correctly without a second column to join |
| 23 | Byes are not written as matches | A row with a `Bye` flag | Nobody shot it. A row would put a win on an archer's record for turning up and divide every win rate by the wrong number |
| 24 | Ids from the roster only after the document's own entry list, and only within bow style and gender | Searching the whole 12,513-row roster by name | The entry list is a few hundred archers who demonstrably shot here. Narrowing the roster first removes most collisions rather than resolving them afterwards; a name still matching two archers gets no id |
| 25 | Match counts checked against the number of archers | Trusting the page | `A-1` for a knockout, `A÷2 × rounds` for a full placement draw. It is the one check that does not depend on how the page was read, so it catches a match read twice or missed |

---

*See [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) for how to work within this architecture.*
