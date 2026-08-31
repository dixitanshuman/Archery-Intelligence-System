"""One reporting run: pick the competition, then drive the existing generator.

**This does not render anything itself.** The squad briefing - the cover, the
ratings, the sparklines, the benchmark and distribution charts, the level-wise
table, the per-athlete cards, the recommendations - is `reporting.pipeline`'s
work and stays exactly as it is. What Rita Reporter adds is:

    which competition          the one most recently ingested, from Postgres
    where the document is      matched back to the PDF in Results/Complete
    the three new sections     elimination, placings, conditions, from Postgres

An earlier version of this module rendered its own simplified report. It was a
worse document than the one the project already produced, and it is gone: there
is one report generator, and this drives it.

The source PDF is found rather than moved. These documents were archived when
they were first processed, and reporting on a competition must not disturb the
ingestion record.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from config import Settings
from rita_reporter.selection import (
    Competition, competition_by_name, latest_competition, squad, vbf_roster,
)
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["RitaReporter", "RitaReport", "find_source"]

#: Rita's own output root, deliberately not `Results/Reports`. That folder is
#: `build_competition_report.py`'s, and both use `NN Name (AAI-id)` for athlete
#: files - so sharing it means two systems silently overwriting each other
#: wherever an index coincides. This is not hypothetical; it happened.
_REPORTS_DIR = Path("Results") / "Squad Reports"

#: Where processed competition PDFs live.
_SOURCE_DIRS = ("Results/Complete", "Results/Completed Reports",
                "Results/Incomplete")


@dataclass(slots=True)
class RitaReport:
    """What one run produced."""

    competition: Competition | None = None
    source_pdf: Path | None = None
    folder: Path | None = None
    entrants: int = 0
    athletes: int = 0
    absent: list[str] = field(default_factory=list)
    roster_size: int = 0
    roster_file: str = ""
    extras_summary: str = ""
    written: list[Path] = field(default_factory=list)
    message: str = ""
    duration_seconds: float = 0.0
    dry_run: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and (self.dry_run or bool(self.written))


def find_source(filename: str, root: Path) -> Path | None:
    """The competition's own PDF, wherever it was filed after processing.

    Matched on the exact recorded filename first, then on a leading part of the
    stem, so a document that picked up a `(1)` suffix on re-upload still
    resolves to the right competition.
    """
    if not filename:
        return None
    directories = [root / directory for directory in _SOURCE_DIRS]
    for directory in directories:
        exact = directory / filename
        if exact.is_file():
            return exact
    stem = Path(filename).stem.rstrip(". ").casefold()
    if not stem:
        return None
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.pdf")):
            if path.stem.rstrip(". ").casefold().startswith(stem[:60]):
                return path
    return None


class RitaReporter:
    """Reports on the most recently ingested national competition."""

    def __init__(self, settings: Settings, *, use_weather: bool = True,
                 folder_name: str = "", reports_dir: Path | None = None,
                 interactive: bool = True):
        self._settings = settings
        self._use_weather = use_weather
        self._folder_name = folder_name.strip()
        # Absolute: `reporting.document` renders through a file:// URI, and a
        # relative path has no URI form at all.
        self._reports_dir = Path(reports_dir or _REPORTS_DIR).resolve()
        self._interactive = interactive

    def gather(self, name: str = "") -> RitaReport:
        """Choose the competition and locate everything, writing nothing."""
        report = RitaReport()

        competition = (competition_by_name(name) if name
                       else latest_competition())
        if competition is None:
            report.error = (
                f"no national competition matches '{name}'" if name else
                "there are no national competitions in the database")
            return report
        report.competition = competition

        roster, filename = vbf_roster()
        report.roster_size = len(roster)
        report.roster_file = filename
        entrants, absent = squad(competition, roster)
        report.entrants = len(entrants)
        report.athletes = len({record.athlete_id for record in entrants})
        report.absent = absent

        report.source_pdf = find_source(competition.source_document,
                                        self._settings.paths.project_root)
        if report.source_pdf is None:
            report.error = (
                f"the source document for this competition is not on disk: "
                f"'{competition.source_document[:70]}'. The qualification "
                f"analysis is built from the PDF, so it cannot be rebuilt "
                f"without it.")
            return report

        report.folder = (self._reports_dir
                         / (self._folder_name or self._folder(competition)))
        return report

    def run(self, name: str = "", *, dry_run: bool = False) -> RitaReport:
        started = time.monotonic()
        report = self.gather(name)
        report.dry_run = dry_run
        if report.error or report.competition is None:
            report.duration_seconds = time.monotonic() - started
            return report

        if dry_run:
            report.duration_seconds = time.monotonic() - started
            return report

        try:
            self._generate(report)
        except Exception as exc:                        # noqa: BLE001
            logger.exception("Report generation failed")
            report.error = f"{type(exc).__name__}: {exc}"

        report.duration_seconds = time.monotonic() - started
        return report

    def _generate(self, report: RitaReport) -> None:
        """Run the project's report generator, with the extra sections fed in."""
        from analysis.scoring import load_benchmark_rows
        from analysis.sources import (
            CONFIRMED_ALIASES_FILE, EXCLUDED_NAMES_FILE, SOURCE_SPECS,
            VBF_PROFILE_SPEC, load_confirmed_aliases, load_excluded_names,
            read_sheet, resolve_sources,
        )
        from processors.clarification import (
            ClarificationService, ClarificationStore, DeferredProvider,
            InteractiveConsoleProvider,
        )
        from reporting.pipeline import ReportPipeline
        from reporting.squad import load_squad
        from rita_reporter.extras import build_extras
        from rita_reporter.history import international_rows

        settings = self._settings
        paths = settings.paths
        search = (paths.project_root / "Results", paths.project_root)
        # The international master was retired with the legacy archive, so
        # only the national and benchmark workbooks are resolved from disk.
        wanted = tuple(spec for spec in SOURCE_SPECS
                       if spec.key in ("national", "benchmarks"))
        sources = resolve_sources(search, wanted)
        vbf = resolve_sources(search, (VBF_PROFILE_SPEC,))["vbf_profiles"]
        roster = load_squad(read_sheet(vbf))

        store = ClarificationStore(paths.state_dir / "clarification_answers.json")
        provider = (InteractiveConsoleProvider() if self._interactive
                    else DeferredProvider())

        competition = report.competition
        assert competition is not None
        aai_ids = set(roster.ids)

        # Built once and reused: the pipeline asks for it during rendering and
        # the run summary reports on it afterwards, and it costs a weather
        # fetch.
        extras = build_extras(competition, aai_ids,
                              use_weather=self._use_weather)

        pipeline = ReportPipeline(
            settings,
            roster=roster,
            benchmarks=load_benchmark_rows(read_sheet(sources["benchmarks"])),
            national=read_sheet(sources["national"]),
            # From Postgres: there is no international workbook
            # any more, and the live archive is the database.
            international=international_rows(),
            clarifications=ClarificationService(store, provider),
            today=date.today(),
            excluded_names=load_excluded_names(
                paths.project_root / EXCLUDED_NAMES_FILE),
            confirmed_aliases=load_confirmed_aliases(
                paths.project_root / CONFIRMED_ALIASES_FILE),
            keep_html=True,
            extras_for=lambda _summary: extras,
            # The document was archived when it was ingested; reporting on it
            # must not move it again.
            move_source=False,
            report_dir=report.folder,
        )

        assert report.source_pdf is not None
        result = pipeline.process(report.source_pdf)
        report.message = result.message

        if not result.succeeded:
            report.error = result.message or "the report generator failed"
            return

        folder = report.folder
        assert folder is not None
        report.written = sorted(
            path for path in folder.rglob("*")
            if path.is_file() and path.suffix in (".pdf", ".html"))

        bits = []
        if extras.has_brackets:
            bits.append(f"{sum(len(r.matches) for r in extras.runs)} matches")
        if extras.has_placings:
            bits.append(f"{sum(extras.medals.values())} medals")
        bits.append("conditions" if extras.has_weather
                    else "no conditions available")
        report.extras_summary = ", ".join(bits)

    @staticmethod
    def _folder(competition: Competition) -> str:
        when = (competition.comp_date.isoformat() if competition.comp_date
                else "undated")
        return f"{competition.slug} {when}"
