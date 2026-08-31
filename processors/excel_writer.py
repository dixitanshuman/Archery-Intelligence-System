"""Excel output: one workbook per document, plus the shared master workbook.

Both writers take an :class:`ExtractionResult` and know nothing about fields or
document types - columns are derived from whatever the schema produced.

Individual workbooks carry more than the data. Alongside the record sheets they
include the document-level fields, a provenance sheet (every value with its
confidence, strategy, page and raw source text) and an issues sheet. When a
value looks wrong six months from now, the workbook itself explains where it
came from.

Writes are atomic: content goes to a temporary file that is renamed over the
target, so an interrupted run can never leave a half-written workbook behind.
The master workbook is additionally guarded by a lock file, so two concurrent
runs cannot interleave appends and lose rows.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from config import ExcelConfig
from core.errors import MasterWorkbookError, OutputWriteError
from core.models import ExtractionResult, ValidationIssue
from utils.helpers import coerce_display, truncate, utc_now_iso
from utils.logger import get_logger
from utils.paths import atomic_replace, ensure_dir, long_path, path_exists, safe_stem

logger = get_logger(__name__)

__all__ = ["IndividualExcelWriter", "MasterExcelWriter", "build_master_rows"]

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_MAX_SHEET_NAME = 31  # Excel's hard limit.
_MAX_CELL_CHARS = 32_000  # Excel's limit is 32,767; stay clear of it.
_INVALID_SHEET_CHARS = str.maketrans({c: "-" for c in "[]:*?/\\"})


def _sheet_name(raw: str, used: set[str]) -> str:
    """Return a legal, unique sheet name derived from *raw*."""
    name = (raw or "Sheet").translate(_INVALID_SHEET_CHARS)[:_MAX_SHEET_NAME].strip() or "Sheet"
    candidate, counter = name, 1
    while candidate.casefold() in used:
        suffix = f"_{counter}"
        candidate = name[: _MAX_SHEET_NAME - len(suffix)] + suffix
        counter += 1
    used.add(candidate.casefold())
    return candidate


def _write_header(sheet: Worksheet, columns: Sequence[str], config: ExcelConfig) -> None:
    """Write and style a header row, then size the columns sensibly."""
    sheet.append(list(columns))
    for index, _ in enumerate(columns, start=1):
        cell = sheet.cell(row=1, column=index)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=False)

    for index, name in enumerate(columns, start=1):
        width = min(max(len(str(name)) + 4, 12), 60)
        sheet.column_dimensions[get_column_letter(index)].width = width

    if config.freeze_header_row:
        sheet.freeze_panes = "A2"


def _append_row(sheet: Worksheet, values: Iterable[Any]) -> None:
    """Append one row, coercing values into something Excel accepts."""
    sheet.append(
        [
            truncate(v, _MAX_CELL_CHARS) if isinstance(v, str) else v
            for v in (coerce_display(value) for value in values)
        ]
    )


class IndividualExcelWriter:
    """Writes the per-document workbook."""

    def __init__(self, config: ExcelConfig) -> None:
        self._config = config

    def output_path(self, output_dir: Path, source_name: str, sha256: str = "") -> Path:
        """Derive the workbook path for a source document.

        The workbook is named after the source document, as required - but the
        stem is bounded and hash-disambiguated. Source names here reach 200+
        characters, which would push the output path past the Windows MAX_PATH
        limit and make the workbook unopenable.
        """
        stem = safe_stem(
            source_name,
            max_length=self._config.max_output_stem_length,
            disambiguator=sha256[:16] if sha256 else None,
        )
        return output_dir / f"{stem}.xlsx"

    def write(
        self,
        result: ExtractionResult,
        *,
        output_path: Path,
        source_name: str,
        source_sha256: str,
        run_id: str,
    ) -> Path:
        """Write the workbook for one document and return its path.

        Raises:
            OutputWriteError: If the workbook could not be written.
        """
        try:
            workbook = Workbook()
            workbook.remove(workbook.active)
            used: set[str] = set()

            self._write_record_sheets(workbook, result, used)
            self._write_document_sheet(
                workbook, result, used, source_name, source_sha256, run_id
            )
            self._write_provenance_sheet(workbook, result, used)
            if result.issues:
                self._write_issues_sheet(workbook, result.issues, used)

            ensure_dir(output_path.parent)
            with atomic_replace(output_path) as tmp:
                workbook.save(long_path(tmp))
        except Exception as exc:
            raise OutputWriteError(
                f"Could not write workbook {output_path.name}: {exc}"
            ) from exc

        logger.debug("Wrote individual workbook %s", output_path.name)
        return output_path

    # -- sheets ------------------------------------------------------------

    def _write_record_sheets(
        self, workbook: Workbook, result: ExtractionResult, used: set[str]
    ) -> None:
        """One sheet per record type; document fields repeated on every row."""
        document_columns = tuple(result.document_fields)

        record_types = result.record_types()
        if not record_types:
            sheet = workbook.create_sheet(
                _sheet_name(self._config.records_sheet_name, used)
            )
            _write_header(sheet, document_columns or ("(no records extracted)",), self._config)
            if document_columns:
                _append_row(
                    sheet, (result.document_fields[c].value for c in document_columns)
                )
            return

        for record_type in record_types:
            records = list(result.records_of_type(record_type))
            record_columns: dict[str, None] = {}
            for record in records:
                for name in record.column_names():
                    record_columns.setdefault(name, None)

            columns = (*document_columns, *record_columns)
            sheet = workbook.create_sheet(_sheet_name(record_type, used))
            _write_header(sheet, columns, self._config)

            for record in records:
                doc_values = [result.document_fields[c].value for c in document_columns]
                rec_values = [record.get(c).value for c in record_columns]
                _append_row(sheet, (*doc_values, *rec_values))

    def _write_document_sheet(
        self,
        workbook: Workbook,
        result: ExtractionResult,
        used: set[str],
        source_name: str,
        source_sha256: str,
        run_id: str,
    ) -> None:
        """Document-level fields plus the run metadata that produced them."""
        sheet = workbook.create_sheet(_sheet_name(self._config.document_sheet_name, used))
        _write_header(sheet, ("property", "value", "confidence", "reasoning"), self._config)

        metadata = (
            ("source_file", source_name),
            ("source_sha256", source_sha256),
            ("extracted_at", utc_now_iso()),
            ("run_id", run_id),
            ("extractor", result.extractor_name),
            ("schema_version", result.metadata.get("schema_version", "")),
            ("status", result.status.value),
            ("page_count", result.page_count),
            ("record_count", result.record_count),
            ("min_confidence", round(result.min_confidence, 4)),
        )
        for key, value in metadata:
            _append_row(sheet, (key, value, "", ""))

        if result.document_fields:
            _append_row(sheet, ("", "", "", ""))
            for name, value in result.document_fields.items():
                _append_row(sheet, (name, value.value, value.confidence, value.reasoning))

    def _write_provenance_sheet(
        self, workbook: Workbook, result: ExtractionResult, used: set[str]
    ) -> None:
        """Every extracted value with its confidence and source location."""
        sheet = workbook.create_sheet(_sheet_name(self._config.provenance_sheet_name, used))
        _write_header(
            sheet,
            (
                "record_type",
                "record_index",
                "field",
                "value",
                "confidence",
                "strategy",
                "page",
                "locator",
                "raw_text",
                "reasoning",
                "warnings",
            ),
            self._config,
        )

        for name, value in result.document_fields.items():
            _append_row(
                sheet,
                (
                    "(document)",
                    "",
                    name,
                    value.value,
                    value.confidence,
                    value.source.strategy,
                    value.source.page,
                    value.source.locator,
                    value.source.raw_text,
                    value.reasoning,
                    "; ".join(value.warnings),
                ),
            )

        for record in result.records:
            for name, value in record.fields.items():
                _append_row(
                    sheet,
                    (
                        record.record_type,
                        record.index,
                        name,
                        value.value,
                        value.confidence,
                        value.source.strategy,
                        value.source.page,
                        value.source.locator,
                        value.source.raw_text,
                        value.reasoning,
                        "; ".join(value.warnings),
                    ),
                )

    def _write_issues_sheet(
        self, workbook: Workbook, issues: Sequence[ValidationIssue], used: set[str]
    ) -> None:
        """Validation issues, worst first."""
        sheet = workbook.create_sheet(_sheet_name(self._config.issues_sheet_name, used))
        _write_header(
            sheet,
            ("severity", "code", "record_type", "record_index", "field", "message"),
            self._config,
        )
        order = {"error": 0, "warning": 1, "info": 2}
        for issue in sorted(issues, key=lambda i: order.get(i.severity.value, 9)):
            _append_row(
                sheet,
                (
                    issue.severity.value,
                    issue.code,
                    issue.record_type,
                    issue.record_index,
                    issue.field_name,
                    issue.message,
                ),
            )


def build_master_rows(
    result: ExtractionResult,
    *,
    source_name: str,
    source_sha256: str,
    run_id: str,
    config: ExcelConfig,
    record_types: Sequence[str] | None = None,
    exclude_record_types: Sequence[str] = (),
    columns: Sequence[str] | None = None,
    include_empty: bool = True,
) -> list[dict[str, Any]]:
    """Flatten an extraction result into master-workbook rows.

    One row per extracted record, each carrying the document-level fields and
    the provenance columns that let any row be traced back to its source.

    *record_types* and *exclude_record_types* select which kinds of record to
    flatten. One document now produces both qualification rows and elimination
    rows, and each goes to its own master workbook - a qualification row is one
    archer's round score and an elimination row is a contest between two
    archers, so a shared sheet would be half empty whichever row you looked at.

    The qualification master selects by *exclusion* rather than by naming the
    record type it wants, so this stays a framework function: a schema that
    invents a new record type still reaches the master workbook without anyone
    remembering to add it to a list.

    A document that produces no records still contributes one row, so the master
    workbook remains a complete account of what was processed rather than only
    the documents that happened to yield data. Pass ``include_empty=False`` for
    a workbook where that would be noise - the elimination master, where most
    documents have nothing to say.
    """
    provenance_template: dict[str, Any] = {
        "source_file": source_name,
        "source_sha256": source_sha256,
        "extracted_at": utc_now_iso(),
        "run_id": run_id,
    }
    document_values = {name: v.value for name, v in result.document_fields.items()}

    selected = set(record_types) if record_types is not None else None
    rejected = set(exclude_record_types)
    wanted = [
        record
        for record in result.records
        if (selected is None or record.record_type in selected)
        and record.record_type not in rejected
    ]

    if not wanted:
        if not include_empty:
            return []
        return [
            {
                **provenance_template,
                "record_type": "(document)",
                "record_index": 0,
                "min_confidence": round(result.min_confidence, 4),
                **document_values,
            }
        ]

    # *columns* narrows a record to the fields a particular workbook publishes.
    # A record can carry working values a sheet should not show - the
    # elimination records hold the page a match was read from and how its
    # winner was established, which belong in the per-document workbook and not
    # in the master's agreed schema.
    chosen = None if columns is None else list(columns)

    return [
        {
            **provenance_template,
            "record_type": record.record_type,
            "record_index": record.index,
            "min_confidence": round(record.min_confidence, 4),
            **document_values,
            **(
                {name: value.value for name, value in record.fields.items()}
                if chosen is None
                else {name: record.get(name).value for name in chosen}
            ),
        }
        for record in wanted
    ]


class MasterExcelWriter:
    """Appends rows to the single master workbook, creating it on first use.

    Append semantics are strict: existing rows are never rewritten. Columns that
    appear for the first time (because the schema gained a field) are added to
    the right of the existing header, and older rows simply have blanks there -
    a schema change must not invalidate the history.

    Scaling note: openpyxl loads the whole workbook to append. That is
    comfortable into the low hundreds of thousands of rows. Beyond that, keep
    this class's interface and write rows to SQLite or Parquet behind it,
    exporting to Excel on demand.
    """

    def __init__(
        self, config: ExcelConfig, master_path: Path, sheet_name: str | None = None
    ) -> None:
        self._config = config
        self._path = master_path
        self._sheet_name = sheet_name or config.master_sheet_name

    @property
    def path(self) -> Path:
        return self._path

    def append(
        self,
        rows: Sequence[dict[str, Any]],
        *,
        lock_timeout: float = 60.0,
        replace_source_sha256: str | None = None,
    ) -> int:
        """Append *rows* to the master workbook and return how many were added.

        When *replace_source_sha256* is given, rows already in the workbook that
        carry that content hash are removed first, so re-extracting a document
        **replaces** its rows rather than adding a second copy of them.

        That is the one exception to the strict append semantics above, and it
        exists because there was no way to re-extract a document safely: a
        corrected extraction could only be added alongside the original, and
        6,126 duplicate rows accumulated that way before anyone noticed. Replace
        is opt-in per call, so an ordinary append still never rewrites history.

        Raises:
            MasterWorkbookError: On lock timeout, row-limit overflow, or any
                failure to read or write the workbook.
        """
        if not rows:
            return 0

        with _FileLock(self._path, timeout=lock_timeout):
            try:
                workbook, sheet, columns = self._open_or_create()
                columns = self._reconcile_columns(sheet, columns, rows)
                if replace_source_sha256:
                    self._drop_document(sheet, columns, replace_source_sha256)

                projected = sheet.max_row - 1 + len(rows)
                if projected > self._config.max_master_rows:
                    raise MasterWorkbookError(
                        f"Appending {len(rows)} rows would take the master workbook to "
                        f"{projected} rows, past the {self._config.max_master_rows} "
                        "limit. Archive or roll over the master workbook."
                    )

                for row in rows:
                    _append_row(sheet, (row.get(column) for column in columns))

                ensure_dir(self._path.parent)
                with atomic_replace(self._path) as tmp:
                    workbook.save(long_path(tmp))
            except MasterWorkbookError:
                raise
            except PermissionError as exc:
                # Almost always the workbook being open in Excel, which holds an
                # exclusive lock. Say so, rather than reporting "access denied".
                raise MasterWorkbookError(
                    f"Could not write {self._path.name}: it is open in another "
                    "program. Close the workbook in Excel and run again - no data "
                    f"has been lost. ({exc})"
                ) from exc
            except Exception as exc:
                raise MasterWorkbookError(
                    f"Could not append to {self._path.name}: {exc}"
                ) from exc

        logger.debug("Appended %d rows to %s", len(rows), self._path.name)
        return len(rows)

    # -- internals ---------------------------------------------------------

    def _drop_document(
        self, sheet: Worksheet, columns: list[str], sha256: str
    ) -> int:
        """Remove every row carrying *sha256*, returning how many went.

        The sheet is rewritten rather than having rows deleted individually:
        deleting while iterating is error-prone, and the surviving rows are
        written back in their original order so nothing else moves.
        """
        if "source_sha256" not in columns:
            return 0
        index = columns.index("source_sha256")

        kept = [
            row
            for row in sheet.iter_rows(min_row=2, values_only=True)
            if (row[index] if index < len(row) else None) != sha256
        ]
        removed = (sheet.max_row - 1) - len(kept)
        if removed <= 0:
            return 0

        sheet.delete_rows(2, sheet.max_row)
        for row in kept:
            _append_row(sheet, row)
        logger.debug(
            "Replaced %d existing row(s) for %s in %s", removed, sha256[:12], self._path.name
        )
        return removed

    def _open_or_create(self) -> tuple[Workbook, Worksheet, list[str]]:
        """Return the master workbook, its sheet and its current columns."""
        if not path_exists(self._path):
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = self._sheet_name
            return workbook, sheet, []

        workbook = load_workbook(long_path(self._path))
        if self._sheet_name in workbook.sheetnames:
            sheet = workbook[self._sheet_name]
        elif workbook.active.max_row <= 1 and workbook.active.max_column <= 1:
            # An untouched default sheet can be claimed. One that holds data
            # cannot: two writers now share the elimination workbook, one per
            # sheet, and renaming the sibling's sheet would hide its rows.
            sheet = workbook.active
            sheet.title = self._sheet_name
        else:
            # A brand-new sheet has no header to reconcile, and must not be
            # asked for one: reading ``sheet[1]`` materialises that row, after
            # which the header is written to row 2 and every reader sees a
            # blank first line.
            return workbook, workbook.create_sheet(self._sheet_name), []

        header = [
            str(cell.value) for cell in sheet[1] if cell.value is not None
        ] if sheet.max_row >= 1 else []
        return workbook, sheet, header

    def _reconcile_columns(
        self,
        sheet: Worksheet,
        existing: list[str],
        rows: Sequence[dict[str, Any]],
    ) -> list[str]:
        """Ensure the header covers every key present in *rows*.

        New keys are appended to the right; existing columns keep their
        position, so previously written rows stay correctly aligned.
        """
        incoming: dict[str, None] = {}
        for column in self._config.provenance_columns:
            incoming.setdefault(column, None)
        for row in rows:
            for key in row:
                incoming.setdefault(key, None)

        if not existing:
            columns = list(incoming)
            _write_header(sheet, columns, self._config)
            return columns

        columns = list(existing)
        added = [key for key in incoming if key not in set(columns)]
        for key in added:
            columns.append(key)
            cell = sheet.cell(row=1, column=len(columns), value=key)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            sheet.column_dimensions[get_column_letter(len(columns))].width = min(
                max(len(key) + 4, 12), 60
            )

        if added:
            logger.info(
                "Master workbook gained %d new column(s): %s",
                len(added),
                ", ".join(added),
                extra={"event": "master.columns_added", "columns": added},
            )
        return columns


class _FileLock:
    """A minimal cross-process advisory lock built on exclusive file creation.

    Prevents two runs from appending to the master workbook at once, which would
    silently drop one run's rows. Stale locks (from a killed process) are broken
    after *stale_after* seconds so a crash cannot wedge the pipeline forever.
    """

    __slots__ = ("_lock_path", "_timeout", "_stale_after", "_fd")

    def __init__(self, target: Path, timeout: float = 60.0, stale_after: float = 900.0):
        self._lock_path = target.with_name(f".{target.name}.lock")
        self._timeout = timeout
        self._stale_after = stale_after
        self._fd: int | None = None

    def __enter__(self) -> "_FileLock":
        ensure_dir(self._lock_path.parent)
        deadline = time.monotonic() + self._timeout
        locked = long_path(self._lock_path)

        while True:
            try:
                self._fd = os.open(locked, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, str(os.getpid()).encode())
                return self
            except FileExistsError:
                if self._is_stale(locked):
                    logger.warning("Breaking stale lock %s", self._lock_path.name)
                    try:
                        locked.unlink(missing_ok=True)
                    except OSError:
                        pass
                    continue
                if time.monotonic() >= deadline:
                    raise MasterWorkbookError(
                        f"Timed out after {self._timeout:.0f}s waiting for "
                        f"{self._lock_path.name}. Another run may be in progress."
                    ) from None
                time.sleep(0.25)

    def _is_stale(self, locked: Path) -> bool:
        try:
            return (time.time() - locked.stat().st_mtime) > self._stale_after
        except OSError:
            return False

    def __exit__(self, *exc_info: object) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        try:
            long_path(self._lock_path).unlink(missing_ok=True)
        except OSError:
            logger.debug("Could not remove lock file %s", self._lock_path)
