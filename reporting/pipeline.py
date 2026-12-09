"""Wiring, and the order the steps have to happen in.

One method, :meth:`ReportPipeline.process`, takes a competition PDF and returns a
:class:`ReportResult`. The order is deliberate and mirrors the discipline
``processors.file_processor`` already follows::

    extract -> identify the squad -> build history -> analyse
            -> render -> write the PDF -> archive the source

**The source PDF is moved last, and only after the PDF is safely written.** The
reverse order risks a document archived with no report to show for it. This order
risks the opposite - a report written while the source stays in ``Generate
Report`` - which is harmless and self-correcting: the next run simply regenerates
the report, and regeneration is deterministic.

**The original is never deleted.** It is moved, and onto a name that is made
unique if something is already there, so two competitions that happen to share a
filename cannot overwrite each other.

Failure at any step leaves the PDF exactly where it was, with a message saying
what to do about it. Nothing is archived on a failed run, because a document in
``Completed Reports`` is a claim that a report exists for it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from analysis.merge import merge_qualifications
from analysis.records import CompetitionKey, parse_competition_date
from analysis.scoring import BenchmarkRow
from openpyxl import load_workbook

from config import Settings
from core.errors import DocumentExtractionError, OutputWriteError
from processors.clarification import ClarificationService
from processors.mover import FileMover
from reporting.branding import Brand, load_brand
from reporting.document import write_pdf
from reporting.i18n import ENGLISH, KOREAN, language_suffix, localise
from reporting.extraction import CompetitionDocument, read_competition
from reporting.history import HistoryIndex, analyse_squad, build_history
from reporting.insights import Recommendation, recommendations_for
from reporting.metrics import EntryAnalysis
from reporting.ranking import rank_competitions
from reporting.render import (
    VARIANT_DETAILED,
    VARIANT_QUALIFICATION,
    render_athlete_report,
    render_report,
)
from reporting.squad import SquadMatch, SquadRoster, find_squad_entries
from reporting.summary import SquadSummary, summarise
from utils.logger import get_logger, log_event, processing_file
from utils.names import name_tokens
from utils.paths import ensure_dir, safe_stem

logger = get_logger(__name__)

__all__ = ["ReportResult", "ReportPipeline"]

#: Per-archer reports live here, so the two squad-level reports stay at the top
#: of the competition folder rather than being buried among twenty others.
_ATHLETE_SUBFOLDER = "Athlete Reports"


def _text(value: Any) -> str:
    """A cell as comparable text; blank for anything empty."""
    return "" if value is None else str(value).strip()


def _identity_key(row: Mapping[str, Any]) -> tuple[str, ...]:
    """One archer's result, as both the master and a re-read agree on it."""
    return (
        " ".join(sorted(name_tokens(_text(row.get("Name"))))),
        _text(row.get("Event Name")),
        _text(row.get("Event Distance")),
        _text(row.get("Total")),
    )


def _master_rows(path: Path, sheet_name: str) -> Iterator[dict[str, Any]]:
    """The master's rows as dictionaries, read once and streamed."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        header = [_text(cell) for cell in next(rows)]
        for values in rows:
            yield dict(zip(header, values))
    finally:
        book.close()


@dataclass(slots=True)
class ReportResult:
    """What one competition PDF produced."""

    source: Path
    succeeded: bool = False
    message: str = ""
    #: The folder holding every report for this competition.
    report_dir: Path | None = None
    #: The squad-level qualification briefing.
    report_path: Path | None = None
    #: The same briefing in each further language asked for - Korean today, for
    #: the coach who reads it. Same figures, same pages, so the two can be read
    #: side by side.
    translated_reports: list[Path] = field(default_factory=list)
    #: One report per archer.
    athlete_reports: list[Path] = field(default_factory=list)
    archived_to: Path | None = None
    document: CompetitionDocument | None = None
    summary: SquadSummary | None = None
    entries: list[EntryAnalysis] = field(default_factory=list)
    matches: list[SquadMatch] = field(default_factory=list)
    error_type: str | None = None

    def summary_line(self) -> str:
        state = "OK" if self.succeeded else "FAILED"
        return f"{state:<7} {self.source.name} - {self.message}"


class ReportPipeline:
    """Turns one competition PDF into one report, then archives the PDF."""

    def __init__(
        self,
        settings: Settings,
        *,
        roster: SquadRoster,
        benchmarks: dict[str, BenchmarkRow],
        national: Sequence[dict],
        international: Sequence[dict],
        clarifications: ClarificationService,
        today: date | None = None,
        min_score: float | None = None,
        excluded_names: frozenset[str] = frozenset(),
        confirmed_aliases: frozenset[tuple[str, str]] = frozenset(),
        dry_run: bool = False,
        keep_html: bool = False,
        detailed: bool = False,
        languages: Sequence[str] = (KOREAN,),
        extras_for=None,
        move_source: bool = True,
        report_dir: Path | None = None,
    ) -> None:
        self._settings = settings
        self._roster = roster
        self._benchmarks = benchmarks
        self._national = national
        self._international = international
        self._clarifications = clarifications
        self._today = today or date.today()
        # Further editions of the squad briefing. English is always written and
        # is not listed here.
        self._languages = tuple(lang for lang in languages if lang != ENGLISH)
        self._min_score = min_score
        self._excluded_names = excluded_names
        self._confirmed_aliases = confirmed_aliases
        self._dry_run = dry_run
        self._keep_html = keep_html
        self._detailed = detailed
        self._mover = FileMover(settings.paths.completed_reports_dir, dry_run=dry_run)
        #: Called with the finished summary to supply the elimination,
        #: placings and conditions sections. Those come from Postgres rather
        #: than the PDF, so they are injected rather than read here.
        self._extras_for = extras_for
        #: Rita Reporter reports on documents that were archived long ago, so
        #: it must not move anything.
        self._move_source = move_source
        #: An explicit output folder, for a caller that names its own.
        self._report_dir_override = report_dir
        # Read once per run rather than per document: the logo is the same for
        # every report and base64-encoding it is not free.
        self._brand: Brand = load_brand(settings.paths.brand_logo_path)

    # -- discovery ---------------------------------------------------------

    def waiting(self) -> list[Path]:
        """Competition PDFs waiting in the watched folder, in a stable order."""
        directory = self._settings.paths.generate_report_dir
        if not directory.is_dir():
            return []
        extensions = self._settings.extraction.supported_extensions
        return sorted(
            (
                path
                for path in directory.iterdir()
                if path.is_file()
                and path.suffix.lower() in extensions
                and not path.name.startswith("~$")
            ),
            key=lambda p: p.name.casefold(),
        )

    # -- one document ------------------------------------------------------

    def process(self, path: Path) -> ReportResult:
        """Generate one report. Never raises; every outcome comes back as a result."""
        result = ReportResult(source=path)
        with processing_file(path.name):
            try:
                self._process(path, result)
            except DocumentExtractionError as exc:
                result.message = str(exc)
                result.error_type = type(exc).__name__
                logger.warning("%s: %s", type(exc).__name__, exc)
            except Exception as exc:  # noqa: BLE001 - the containment boundary
                logger.exception("Unexpected error generating a report for %s", path.name)
                result.message = f"{type(exc).__name__}: {exc}"
                result.error_type = type(exc).__name__

        log_event(
            logger,
            "report.processed",
            message=result.summary_line(),
            succeeded=result.succeeded,
            report=str(result.report_path) if result.report_path else None,
            archived_to=str(result.archived_to) if result.archived_to else None,
        )
        return result

    def _process(self, path: Path, result: ReportResult) -> None:
        document = read_competition(path, self._settings.extraction,
                                    answers=self._clarifications.known_answers())
        result.document = document
        self._adopt_master_identifiers(document)

        # The competition's own scores, merged exactly as history is merged, so
        # the current score is computed by identical code.
        current = merge_qualifications(
            document.rows, [], **self._merge_kwargs()
        )
        if not current.scores:
            raise DocumentExtractionError(
                f"{path.name} produced {document.row_count} extracted row(s), but "
                "none survived validation as usable qualification results. Check "
                "the Excluded Scores logic: rows need an AAI id, a readable date, "
                "a total, a known age level, a Recurve or Compound event and a "
                "known distance."
            )

        current_keys: list[CompetitionKey] = list(current.competitions)
        current_ranks = rank_competitions(current.scores)

        matches = find_squad_entries(
            self._roster,
            current.scores,
            clarifications=self._clarifications,
            source_file=path.name,
            source_sha256=document.sha256,
        )
        result.matches = list(matches)

        if not any(m.competed for m in matches):
            raise DocumentExtractionError(
                f"No VBF athlete was found in {path.name}. The competition holds "
                f"{len(current.scores)} qualification result(s) and the squad has "
                f"{len(self._roster)} athlete(s), but none of the squad's AAI ids "
                "or names appear in it. Either the squad did not enter this "
                "competition, or Player_Profile_VBF.xlsx needs updating. The PDF "
                "has been left in place."
            )

        history = build_history(
            self._national,
            self._international,
            exclude=current_keys,
            min_score=self._min_score,
            excluded_names=self._excluded_names,
            confirmed_aliases=self._confirmed_aliases,
        )

        entries = analyse_squad(
            matches,
            history,
            benchmarks=self._benchmarks,
            current_ranks=current_ranks,
            today=self._today,
        )
        result.entries = list(entries)

        summary = summarise(
            entries,
            matches,
            competition_name=document.competition_name or path.stem,
            competition_date=parse_competition_date(document.competition_date),
            venue=document.venue,
        )
        result.summary = summary

        # Squad members who competed but whose round carries no comparable
        # total. The summary is built from rated entries, so without this they
        # are counted as absent - which turned ten athletes into six on the
        # cover and fifteen absentees into nineteen.
        extras_now = self._extras_for(summary) if self._extras_for else None
        if extras_now is not None and extras_now.single_distance:
            summary = summarise(
                entries,
                matches,
                competition_name=document.competition_name or path.stem,
                competition_date=parse_competition_date(document.competition_date),
                venue=document.venue,
                uncomparable=[(name, aai_id)
                              for name, aai_id, *_ in extras_now.single_distance],
            )
            result.summary = summary

        recommendations = recommendations_for(entries)
        generated = datetime.now()

        folder = self._report_dir_override or self._report_dir(summary)
        ensure_dir(folder)
        result.report_dir = folder
        athlete_folder = folder / _ATHLETE_SUBFOLDER

        by_athlete = self._group_by_athlete(entries)
        report_one = folder / "1 Overall Report.pdf"

        if self._dry_run:
            result.succeeded = True
            result.report_path = report_one
            result.message = (
                f"dry run: would write {report_one.name} plus "
                f"{len(by_athlete)} archer report(s) into {folder.name}/, "
                "and archive the source"
            )
            return

        # The squad-level qualification briefing. There is deliberately no
        # separate short "overview" edition: it repeated this report's first
        # three pages verbatim, so a reader had two documents to reconcile and
        # nothing extra to read.
        summary_html = render_report(
            document=document,
            summary=summary,
            entries=entries,
            matches=matches,
            recommendations=recommendations,
            brand=self._brand,
            generated=generated,
            variant=VARIANT_DETAILED if self._detailed else VARIANT_QUALIFICATION,
            extras=self._extras_for(summary) if self._extras_for else None,
        )
        result.report_path = write_pdf(
            summary_html, report_one, keep_html=self._keep_html
        )

        for language in self._languages:
            target = folder / f"1 Overall Report{language_suffix(language)}.pdf"
            try:
                result.translated_reports.append(
                    write_pdf(
                        localise(summary_html, language),
                        target,
                        keep_html=self._keep_html,
                    )
                )
            except (DocumentExtractionError, OSError) as exc:
                # A translated edition failing must not cost the English one,
                # which is already on disk.
                logger.warning("Could not write %s: %s", target.name, exc)

        # One report per archer, in their own subfolder so the squad-level
        # report stays visible at the top of the competition folder.
        ensure_dir(athlete_folder)
        failures: list[str] = []
        for index, (aai_id, athlete_entries) in enumerate(by_athlete, start=1):
            target = athlete_folder / self._athlete_filename(index, athlete_entries)
            try:
                html = render_athlete_report(
                    athlete_entries=athlete_entries,
                    summary=summary,
                    document=document,
                    brand=self._brand,
                    generated=generated,
                )
                result.athlete_reports.append(
                    write_pdf(html, target, keep_html=self._keep_html)
                )
            except (DocumentExtractionError, OSError) as exc:
                # One athlete's report failing must not cost the squad reports,
                # which are already on disk.
                logger.warning("Could not write %s: %s", target.name, exc)
                failures.append(f"{athlete_entries[0].member.name}: {exc}")

        # Archers who reached the bracket and have no comparable score get a
        # page of their own. They cannot appear above: that loop is driven by
        # the qualification analysis, which needs a total, and theirs is null
        # by design. Without this a fifth-place finisher had no page at all.
        result.athlete_reports.extend(
            self._bracket_only_reports(
                athlete_folder, summary, document, generated,
                already={aai_id for aai_id, _ in by_athlete},
            )
        )

        # Archived only now, with every report safely on disk.
        if self._move_source:
            result.archived_to = self._mover.move(path)
        result.succeeded = True
        result.message = (
            f"{summary.athletes} athlete(s), {summary.entries} entry/entries, "
            f"{summary.personal_bests} two-year best(s) beaten -> {folder.name}/ "
            f"({1 + len(result.athlete_reports)} PDF(s))"
            + (f"; {len(failures)} archer report(s) failed" if failures else "")
        )

    def _bracket_only_reports(self, folder, summary, document, generated,
                              *, already: set[str]) -> list:
        """One page each for archers with a bracket run and no usable score."""
        extras = self._extras_for(summary) if self._extras_for else None
        if extras is None:
            return []

        from reporting.bracket_report import render_bracket_report

        written = []
        for run in extras.runs:
            # Anyone without a normal report, whether or not they reached the
            # bracket. Paras Hooda shot the same single-distance round as the
            # other three and simply did not qualify for the draw; requiring a
            # bracket run left the one who competed and lost with no page at
            # all, which is the gap this whole module exists to close.
            if run.aai_id in already:
                continue
            target = folder / f"B{len(written) + 1:02d} {run.name} ({run.aai_id}).pdf"
            try:
                html = render_bracket_report(
                    run=run,
                    competition=(document.competition_name
                                 or summary.competition_name),
                    competition_date=(document.competition_date
                                      or str(summary.competition_date or "")),
                    brand=self._brand,
                    generated=generated,
                    qualification_score=self._single_distance_score(run),
                )
                ensure_dir(folder)
                written.append(write_pdf(html, target, keep_html=self._keep_html))
            except (DocumentExtractionError, OSError) as exc:
                # As with the athlete reports: one failure must not cost the
                # squad reports, which are already on disk. AttributeError is
                # deliberately NOT caught: it means this code is wrong, and
                # swallowing it is how three missing reports looked like a
                # design limit rather than a typo.
                logger.warning("Could not write %s: %s", target.name, exc)
        return written

    @staticmethod
    def _single_distance_score(run) -> int | None:
        """The one distance this archer shot, where the archive holds it."""
        try:
            from database.connection import fetch_all
            rows = fetch_all(
                "select q.score_1 from qualification_results q "
                "join athletes a on a.athlete_id = q.athlete_id "
                "where a.aai_id = %(id)s and q.distances_recorded = 1 "
                "order by q.result_id desc limit 1", {"id": run.aai_id})
        except Exception:                     # noqa: BLE001 - a score is a nicety
            return None
        return int(rows[0]["score_1"]) if rows and rows[0]["score_1"] else None

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _group_by_athlete(
        entries: Sequence[EntryAnalysis],
    ) -> list[tuple[str, list[EntryAnalysis]]]:
        """Entries grouped per archer, best score first.

        Ordering the archers by their strongest result means the individual
        reports are numbered in the same order the summary table lists them.
        """
        grouped: dict[str, list[EntryAnalysis]] = {}
        for entry in entries:
            grouped.setdefault(entry.member.aai_id, []).append(entry)
        for group in grouped.values():
            group.sort(key=lambda e: (e.distance, e.level))
        return sorted(
            grouped.items(), key=lambda kv: -max(e.current_score for e in kv[1])
        )

    def _adopt_master_identifiers(self, document: CompetitionDocument) -> None:
        """Fill in identifiers the document itself does not print.

        Nearly every competition prints a registration number against each
        archer, so re-reading the PDF here yields rows ready to score. The
        senior nationals at Shillong does not: the Archery Association's
        compilation of it is ianseo's own output, which prints none, and the
        numbers were worked out once at ingest and written to the master.
        Re-extracting threw all 520 rows away on the identifier gate, and a
        competition the archive holds in full produced no report at all.

        So where the master already holds this very document - matched on its
        checksum, not its name - its identifiers are adopted by the rows that
        arrive without one, along with the printed rank and the X and 10 counts
        the compilation also omits. A row the PDF does print a number against
        keeps it, so for every other document this changes nothing.

        Archers are matched on name, event, distance and total together: two
        archers of one name in one event are told apart by their scores, and a
        key matching anything other than exactly one master row is left alone
        rather than filled in from whichever row came first.
        """
        master = self._settings.paths.master_excel_path
        if not master.exists():
            return
        blank = [row for row in document.rows if not _text(row.get("AAI_ID"))]
        if not blank:
            return

        held: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
        for row in _master_rows(master, self._settings.excel.master_sheet_name):
            if _text(row.get("source_sha256")) == document.sha256:
                held[_identity_key(row)].append(row)
        if not held:
            return

        filled = 0
        for row in blank:
            matches = held.get(_identity_key(row), ())
            if len(matches) != 1:
                continue
            for name in ("AAI_ID", "KID", "Rank", "X", "Tens"):
                if not _text(row.get(name)):
                    row[name] = matches[0].get(name)
            filled += 1
        if filled:
            logger.info(
                "Adopted %d identifier(s) from the master for %s",
                filled, document.display_name,
                extra={"event": "report.identifiers_adopted", "rows": filled},
            )

    def _merge_kwargs(self) -> dict:
        kwargs: dict = {
            "excluded_names": self._excluded_names,
            "confirmed_aliases": self._confirmed_aliases,
        }
        if self._min_score is not None:
            kwargs["min_score"] = self._min_score
        return kwargs

    def _slug(self, summary: SquadSummary) -> str:
        """``CompetitionName YYYY-MM-DD``, safe as a filename component.

        Competition names in this corpus reach 200 characters and carry
        characters Windows forbids in a path, so they go through ``safe_stem``.
        """
        day = summary.competition_date.isoformat() if summary.competition_date else "undated"
        return safe_stem(
            f"{summary.competition_name} {day}",
            max_length=self._settings.excel.max_output_stem_length,
        )

    def _report_dir(self, summary: SquadSummary) -> Path:
        """One folder per competition, holding every report for it.

        Grouping by competition rather than pouring 20-odd PDFs into a single
        directory is what makes the output browsable: a coach opens the
        competition they care about and finds the squad summary and every
        athlete's own report side by side.
        """
        folder = self._settings.paths.reports_dir / self._slug(summary)
        ensure_dir(folder)
        return folder

    def _athlete_filename(self, index: int, entries: Sequence[EntryAnalysis]) -> str:
        """``NN Name (AAI-id).pdf``, ordered by the athlete's strongest score.

        The numeric prefix makes the folder sort in the same order as the summary
        table, so "third in the squad table" and "third file" are the same
        athlete.
        """
        member = entries[0].member
        stem = safe_stem(
            f"{index:02d} {member.name} ({member.aai_id})",
            max_length=self._settings.excel.max_output_stem_length,
        )
        return f"{stem}.pdf"
