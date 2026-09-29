"""Central configuration for the document extraction framework.

Every tunable knob lives here. Nothing else in the codebase should hard-code a
path, a threshold or a file extension.

Settings are plain frozen dataclasses so they are trivially testable: a test can
build a `Settings` pointing at a temporary directory and pass it to any
component. Environment variables provide deployment-time overrides without code
changes (see `Settings.from_env`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parent

_ENV_PREFIX: Final[str] = "DOCEX_"


def _env_str(name: str, default: str) -> str:
    return os.environ.get(f"{_ENV_PREFIX}{name}", default)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(f"{_ENV_PREFIX}{name}")
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError as exc:  # pragma: no cover - misconfiguration guard
        raise ValueError(f"{_ENV_PREFIX}{name} must be a number, got {raw!r}") from exc


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(f"{_ENV_PREFIX}{name}")
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - misconfiguration guard
        raise ValueError(f"{_ENV_PREFIX}{name} must be a whole number, got {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(f"{_ENV_PREFIX}{name}")
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# ---------------------------------------------------------------------------
# Path configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PathConfig:
    """Filesystem layout.

    All directories are created on demand by :meth:`ensure_directories` so a
    fresh clone of the repository works without manual setup.
    """

    project_root: Path = PROJECT_ROOT

    #: Directory scanned for work. Files stay here until they succeed.
    incomplete_dir: Path = PROJECT_ROOT / "Results" / "Incomplete"
    #: Successfully processed originals are moved here.
    complete_dir: Path = PROJECT_ROOT / "Results" / "Complete"
    #: One workbook per source document.
    individual_excel_dir: Path = PROJECT_ROOT / "Results" / "Individual Excels"
    #: One workbook per competition holding its match play alone. The
    #: per-document workbook above already carries the same rows beside the
    #: qualification ones; this is the same data on its own, for anyone whose
    #: question is only about the brackets.
    individual_elimination_dir: Path = (
        PROJECT_ROOT / "Results" / "Individual Elimination Excels"
    )
    #: Aggregated workbook containing every row from every processed document.
    master_excel_path: Path = PROJECT_ROOT / "Results" / "Master_Results.xlsx"
    #: Match-play results, kept in their own workbook rather than mixed into the
    #: qualification master. A qualification row is one archer's round score and
    #: an elimination row is a contest between two archers: they share no
    #: columns beyond the competition, and every analysis reads one or the
    #: other. Naming follows Master_Results_International.xlsx.
    elimination_master_excel_path: Path = (
        PROJECT_ROOT / "Results" / "Master_Results_Elimination.xlsx"
    )
    #: The Event-2 round robin the selection trials shoot after qualification:
    #: one sheet of match lines, one of the pool table each finished on. A third
    #: workbook rather than a sheet in the elimination master, because a round
    #: robin line is one archer's score in a pool match and names no opponent,
    #: while an elimination row is a contest between two named archers.
    round_robin_master_excel_path: Path = (
        PROJECT_ROOT / "Results" / "Master_Results_RoundRobin.xlsx"
    )
    #: The combined Event-1 + Event-2 + Event-3 standing a selection trial is
    #: decided on. A fourth workbook rather than a sheet beside the round robin,
    #: because a round robin line is one archer's score in one pool match and a
    #: standing row is that archer's whole trial reduced to one total and one
    #: rank. They share no columns beyond the competition.
    trial_standings_master_excel_path: Path = (
        PROJECT_ROOT / "Results" / "Master_Results_TrialStandings.xlsx"
    )
    #: One row per competition: what it was called, when, where, and what kind
    #: of event it was. An analysis selects on the kind before it averages
    #: anything - a ranking tournament, a championship and a selection trial
    #: are different tests of an archer.
    competition_master_excel_path: Path = (
        PROJECT_ROOT / "Results" / "Master_Competitions.xlsx"
    )

    # -- Competition report generator -------------------------------------
    #: Watched for competition PDFs. A PDF here produces a VBF squad report.
    generate_report_dir: Path = PROJECT_ROOT / "Results" / "Generate Report"
    #: Finished PDF reports.
    reports_dir: Path = PROJECT_ROOT / "Results" / "Reports"
    #: Competition PDFs archived after their report was written. The source is
    #: moved here, never deleted - the report is derived data and the document
    #: it came from is the only primary record.
    completed_reports_dir: Path = PROJECT_ROOT / "Results" / "Completed Reports"

    #: Organisation logo placed on the report cover. Optional: a missing file
    #: produces an unbranded report rather than a failure, so a fresh clone still
    #: generates one.
    brand_logo_path: Path = PROJECT_ROOT / "vbf_logo.jpg"

    #: The national athlete roster. Elimination brackets print names without
    #: identifiers, so a bracket name that the document's own entry list cannot
    #: identify is looked up here. Optional: without it the matches are still
    #: recorded, by name.
    player_profile_path: Path = PROJECT_ROOT / "Results" / "player_profile_master.xlsx"

    #: Identifications an operator made by hand, for the names no rule can
    #: settle - two archers of the same name in the same event. Consulted
    #: before the document and the roster, and optional: without it those
    #: names simply keep no identifier.
    elimination_id_decisions_path: Path = (
        PROJECT_ROOT / "Results" / "Elimination ID Decisions.xlsx"
    )

    logs_dir: Path = PROJECT_ROOT / "Logs"
    #: Machine-readable per-run event streams (JSON Lines).
    run_logs_dir: Path = PROJECT_ROOT / "Logs" / "runs"
    #: Durable framework state: processing ledger, clarification store.
    state_dir: Path = PROJECT_ROOT / "Logs" / "state"

    def all_directories(self) -> tuple[Path, ...]:
        """Return every directory the framework needs to exist."""
        return (
            self.incomplete_dir,
            self.complete_dir,
            self.individual_excel_dir,
            self.individual_elimination_dir,
            self.master_excel_path.parent,
            self.elimination_master_excel_path.parent,
            self.competition_master_excel_path.parent,
            self.generate_report_dir,
            self.reports_dir,
            self.completed_reports_dir,
            self.logs_dir,
            self.run_logs_dir,
            self.state_dir,
        )

    def ensure_directories(self) -> None:
        """Create every required directory. Idempotent."""
        # Imported lazily to keep config.py free of intra-project imports,
        # which keeps it safe to import from anywhere without cycles.
        from utils.paths import ensure_dir

        for directory in self.all_directories():
            ensure_dir(directory)


# ---------------------------------------------------------------------------
# Extraction configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExtractionConfig:
    """Controls how documents are read and how uncertainty is treated."""

    #: Extensions the scanner will pick up. Lowercase, dot-prefixed.
    #: Add ".docx" / ".xlsx" / ".png" here once the matching loader is enabled.
    supported_extensions: frozenset[str] = frozenset({".pdf"})

    #: Fields at or above this confidence are accepted silently.
    confidence_threshold: float = 0.80

    #: Below this, the framework will not even ask - it reports a hard failure
    #: rather than a clarification, because the extraction is not trustworthy
    #: enough for a yes/no question to rescue it.
    confidence_floor: float = 0.30

    #: A loaded document yielding fewer than this many characters of text is
    #: treated as "not machine readable" (scanned image, corrupt, or encrypted)
    #: instead of silently producing zero rows. Empty output is never success.
    min_text_chars: int = 200

    #: Minimum fraction of pages that must carry text. An absolute character
    #: count alone is not enough: a scanned 56-page document in this corpus has
    #: a readable cover page and 54 image-only pages, clearing `min_text_chars`
    #: comfortably while being 96% unextractable. Set to 0.0 to disable.
    min_text_page_ratio: float = 0.5

    #: Retry a document with the OCR loader when it has no usable text layer.
    #: OCR is slow and less accurate, so it is a fallback, never the first
    #: choice - a document with a real text layer never reaches it.
    enable_ocr: bool = True

    #: Rendering resolution for OCR. Higher is slower but reads small print
    #: better.
    ocr_dpi: int = 200

    #: Hard ceiling to stop a pathological file from exhausting memory.
    max_pages: int = 5_000
    max_file_size_mb: float = 200.0

    #: When True the pipeline pauses and asks the operator about ambiguous
    #: fields. When False (the default, and the right choice for batch runs)
    #: questions are written to the clarification store and the file is left in
    #: place for a later pass.
    interactive: bool = False


# ---------------------------------------------------------------------------
# Excel configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExcelConfig:
    """Workbook naming, sheet layout and append behaviour."""

    master_sheet_name: str = "Master"
    #: Sheets of the elimination master. Matches and final placings are
    #: different shapes, so they get a sheet each rather than a sparse union.
    elimination_sheet_name: str = "Matches"
    elimination_ranks_sheet_name: str = "Final Ranks"
    competition_sheet_name: str = "Competitions"
    records_sheet_name: str = "Records"
    document_sheet_name: str = "Document"
    provenance_sheet_name: str = "Provenance"
    issues_sheet_name: str = "Issues"

    #: Prepended to every master row so any row can be traced back to its
    #: source document and run without opening the individual workbook.
    provenance_columns: tuple[str, ...] = (
        "source_file",
        "source_sha256",
        "record_type",
        "record_index",
        "extracted_at",
        "run_id",
        "min_confidence",
    )

    #: Excel's hard limit is 1,048,576 rows. Stop short of it with a clear
    #: error rather than silently truncating the master workbook.
    max_master_rows: int = 1_000_000

    #: Individual workbook filenames are derived from the source filename.
    #: Source names in this project reach 200+ characters, which overflows
    #: Windows MAX_PATH once combined with the output directory, so derived
    #: stems are truncated and disambiguated with a short content hash.
    max_output_stem_length: int = 90

    freeze_header_row: bool = True


# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    """Human-readable and machine-readable logging."""

    level: str = "INFO"
    console_level: str = "INFO"
    file_level: str = "DEBUG"

    log_filename: str = "extraction.log"
    max_bytes: int = 10 * 1024 * 1024
    backup_count: int = 10

    #: Emit a JSON Lines event stream per run alongside the text log. This is
    #: what makes failures debuggable at 1000-file scale - you can filter it.
    jsonl_enabled: bool = True

    date_format: str = "%Y-%m-%d %H:%M:%S"
    console_format: str = "%(asctime)s %(levelname)-8s %(name)-22s %(message)s"
    file_format: str = (
        "%(asctime)s %(levelname)-8s %(name)-28s [%(run_id)s] "
        "[%(current_file)s] %(message)s"
    )


# ---------------------------------------------------------------------------
# Behaviour configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RatingConfig:
    """Which rating model the analysis uses.

    ``v2`` is the model approved on 2026-09-29; ``v1`` is the one before it,
    kept so the revision can be reverted without a code change. See
    `analysis.scoring.MODELS`.
    """

    model_key: str = "v2"


@dataclass(frozen=True, slots=True)
class BehaviourConfig:
    """Pipeline-level policy switches."""

    #: Report what would happen without writing Excel files or moving anything.
    dry_run: bool = False

    #: Move the original into Results/Complete on success. Turning this off is
    #: useful while iterating on a schema against real documents.
    move_on_success: bool = True

    #: Skip documents whose content hash is already in the ledger. Makes reruns
    #: cheap and prevents duplicate rows in the master workbook.
    skip_duplicates: bool = True

    #: Continue to the next file when one raises. Switching this off is a
    #: debugging aid only - production runs should always continue.
    continue_on_error: bool = True

    #: Stop the whole run after this many consecutive unexpected errors, which
    #: usually signals a systemic problem rather than bad input.
    consecutive_error_limit: int = 25

    #: Process files in a stable, reproducible order.
    sort_files: bool = True

    #: Read the elimination brackets as well as the qualification tables. Off
    #: only as a diagnostic - a document processed with this off records that
    #: fact in the ledger and is picked up again by a later run.
    extract_eliminations: bool = True

    #: Re-open a document whose qualification rows are already in the master to
    #: read its brackets, without touching the qualification master.
    #:
    #: The corpus was extracted before the elimination phase existed, and its
    #: master workbook has since had manual identity corrections applied. A full
    #: reprocess would duplicate every qualification row and discard that work,
    #: so an already-completed document is topped up instead: brackets only,
    #: elimination master only.
    top_up_eliminations: bool = True


# ---------------------------------------------------------------------------
# Aggregate
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Settings:
    """The single settings object passed through the application."""

    paths: PathConfig = field(default_factory=PathConfig)
    extraction: ExtractionConfig = field(default_factory=ExtractionConfig)
    excel: ExcelConfig = field(default_factory=ExcelConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    behaviour: BehaviourConfig = field(default_factory=BehaviourConfig)
    rating: RatingConfig = field(default_factory=RatingConfig)

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings, applying ``DOCEX_*`` environment overrides."""
        base = cls()
        root = Path(_env_str("PROJECT_ROOT", str(base.paths.project_root))).resolve()

        paths = base.paths
        if root != base.paths.project_root:
            paths = PathConfig(
                project_root=root,
                incomplete_dir=root / "Results" / "Incomplete",
                complete_dir=root / "Results" / "Complete",
                individual_excel_dir=root / "Results" / "Individual Excels",
                individual_elimination_dir=(
                    root / "Results" / "Individual Elimination Excels"
                ),
                master_excel_path=root / "Results" / "Master_Results.xlsx",
                elimination_master_excel_path=(
                    root / "Results" / "Master_Results_Elimination.xlsx"
                ),
                round_robin_master_excel_path=(
                    root / "Results" / "Master_Results_RoundRobin.xlsx"
                ),
                trial_standings_master_excel_path=(
                    root / "Results" / "Master_Results_TrialStandings.xlsx"
                ),
                competition_master_excel_path=(
                    root / "Results" / "Master_Competitions.xlsx"
                ),
                generate_report_dir=root / "Results" / "Generate Report",
                reports_dir=root / "Results" / "Reports",
                completed_reports_dir=root / "Results" / "Completed Reports",
                brand_logo_path=root / "vbf_logo.jpg",
                player_profile_path=root / "Results" / "player_profile_master.xlsx",
                elimination_id_decisions_path=(
                    root / "Results" / "Elimination ID Decisions.xlsx"
                ),
                logs_dir=root / "Logs",
                run_logs_dir=root / "Logs" / "runs",
                state_dir=root / "Logs" / "state",
            )

        extraction = replace(
            base.extraction,
            confidence_threshold=_env_float(
                "CONFIDENCE_THRESHOLD", base.extraction.confidence_threshold
            ),
            interactive=_env_bool("INTERACTIVE", base.extraction.interactive),
            # Overridable per run because it is the one setting a scanned
            # document may need changed: one competition in this corpus has no
            # text layer on 54 of its 56 pages, and its brackets read badly at
            # the default. DOCEX_OCR_DPI=300 re-reads it without changing the
            # default for the 41 documents that never reach the OCR path.
            ocr_dpi=_env_int("OCR_DPI", base.extraction.ocr_dpi),
        )
        behaviour = replace(
            base.behaviour,
            dry_run=_env_bool("DRY_RUN", base.behaviour.dry_run),
        )
        logging_cfg = replace(base.logging, level=_env_str("LOG_LEVEL", base.logging.level))
        rating = RatingConfig(model_key=_env_str("RATING_MODEL", base.rating.model_key))

        return replace(
            base,
            paths=paths,
            extraction=extraction,
            behaviour=behaviour,
            rating=rating,
            logging=logging_cfg,
        )

    def validate(self) -> None:
        """Fail fast on nonsensical configuration."""
        ex = self.extraction
        if not 0.0 <= ex.confidence_floor <= ex.confidence_threshold <= 1.0:
            raise ValueError(
                "Require 0 <= confidence_floor <= confidence_threshold <= 1, got "
                f"floor={ex.confidence_floor}, threshold={ex.confidence_threshold}"
            )
        if not ex.supported_extensions:
            raise ValueError("extraction.supported_extensions must not be empty")
        bad = [e for e in ex.supported_extensions if not e.startswith(".") or e != e.lower()]
        if bad:
            raise ValueError(f"Extensions must be lowercase and dot-prefixed: {bad}")


#: Convenience default used by the CLI. Tests should construct their own.
settings: Final[Settings] = Settings.from_env()
