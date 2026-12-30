"""Load the master workbooks into PostgreSQL.

The workbooks stay the system of record for extraction; this is a projection of
them into a shape a webapp can query. That means the load must be **repeatable**:
running it twice produces the same database, never doubled rows. Every insert is
therefore an upsert or an ``on conflict do nothing``, keyed on the same natural
identity the schema's constraints use.

Three things this module refuses to do quietly
----------------------------------------------
**Guess an archer.** A name with no AAI id is linked to an existing athlete only
when exactly one athlete carries that name key. Where two archers share a name,
the row keeps no identifier rather than being filed under whichever was found
first - the same rule the elimination extractor already follows.

**Drop a row silently.** Anything not loaded is counted and written to
``data_quality_issues`` with the reason, so "21,858 rows in, 21,845 loaded" can
always be explained.

**Invent a value.** A missing half-score stays null. Zero is a score an archer
can shoot, so writing zero for "not published" would be a fabrication.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import psycopg
from openpyxl import load_workbook

from config import Settings
from database.settings import PROJECT_ROOT
from utils.logger import get_logger
from utils.names import name_tokens, same_person

logger = get_logger(__name__)

__all__ = ["LoadReport", "DatabaseLoader"]

#: The season runs 1 April to 31 March.
_SEASON_START_MONTH = 4

_EXCLUDED_NAMES_FILE = PROJECT_ROOT / "excluded_names.csv"
_CONFIRMED_ALIASES_FILE = PROJECT_ROOT / "confirmed_aliases.csv"
_ROSTER_DUPLICATES_FILE = PROJECT_ROOT / "roster_duplicates.csv"
_IDENTITY_PINS_FILE = PROJECT_ROOT / "identity_pins.csv"


# --------------------------------------------------------------------- helpers


def normalized_name(name: str) -> str:
    """Lowercase, punctuation-free, single-spaced. One definition, from utils."""
    return " ".join(name_tokens(name))


def name_key(name: str) -> str:
    """The name with its parts sorted, so word order stops mattering."""
    return " ".join(sorted(name_tokens(name)))


def parse_date(value: Any) -> date | None:
    """Read the ``DD-MM-YYYY`` the workbooks use, and real dates as themselves."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_distance(value: Any) -> int | None:
    """``'70m'`` becomes ``70``. Metres as a number, not a label."""
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return int(digits) if digits else None


def parse_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def parse_number(value: Any) -> float | None:
    """A decimal, kept as one. Round robin points move in quarters.

    Separate from :func:`parse_int` rather than folded into it: ``-0.25`` is a
    real bonus/penalty and ``int(float(...))`` would silently make it zero.
    """
    if value is None or value == "":
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def clean_text(value: Any) -> str | None:
    """Trim, and treat the literal string ``None`` as absent."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() == "none":
        return None
    return text


def season_of(day: date | None) -> str | None:
    """``2025-26`` for any day in the season beginning 1 April 2025."""
    if day is None:
        return None
    start = day.year if day.month >= _SEASON_START_MONTH else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def load_confirmed_aliases() -> set[tuple[str, str]]:
    """Spellings a person has confirmed belong to an archer already on file.

    A scan damages a name - ``Prince Rajput`` comes out ``Prince Raiput`` -
    and the loader cannot tell that from an id genuinely shared by two
    different archers, so it splits them into two athletes and reports it.
    That default is right: a wrongly merged archer is recoverable, and merging
    two real people silently is not.

    What it needs is a way to be told. This file is that record, and the
    analysis layer already keeps it in the same shape, so a spelling confirmed
    once is honoured by both.

    Returned as ``(aai_id, name_key)`` pairs - the same key the lookup uses, so
    word order cannot make a confirmed alias miss. An alias is only trusted for
    the archer it was confirmed against, never as a global rename.
    """
    if not _CONFIRMED_ALIASES_FILE.exists():
        return set()
    out: set[tuple[str, str]] = set()
    with _CONFIRMED_ALIASES_FILE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # the header row is a column name, not a rule
        for row in reader:
            if len(row) >= 2 and row[0].strip() and not row[0].startswith("#"):
                out.add((row[0].strip(), name_key(row[1])))
    return out


def load_roster_duplicates() -> dict[str, str]:
    """AAI numbers the register issued twice, mapped to the surviving one.

    The roster belongs to the federation, and occasionally it holds one archer
    under two numbers - identical name, date of birth, state, association, even
    the same profile photograph. Loaded as it stands that becomes two athletes,
    and the archer's record splits down the middle depending on which number a
    document happened to print.

    This is not a shared id and does not take the same fix. A shared id is one
    number naming two people and is a defect in a *document*, corrected on the
    row. This is two numbers naming one person and is a defect in the
    *register* - the rows are right, so nothing is rewritten; the retired number
    is mapped, once, everywhere a number arrives.

    A person confirms each entry. Merging two archers who are genuinely
    different is not recoverable, so a matching name and date alone is never
    enough.
    """
    if not _ROSTER_DUPLICATES_FILE.exists():
        return {}
    out: dict[str, str] = {}
    with _ROSTER_DUPLICATES_FILE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # the header row is a column name, not a rule
        for row in reader:
            if len(row) >= 2 and row[0].strip() and not row[0].startswith("#"):
                out[row[0].strip().upper()] = row[1].strip().upper()
    return out


def load_identity_pins() -> dict[str, str]:
    """Archers whose results belong to one number whatever a document prints.

    The strongest rule in this project, and the one to reach for last. The
    others all key on something specific - a confirmed spelling, a retired
    number, a named misprint - and each stops at the case it describes. This one
    keys on the *name*: any row printing it is filed under the pinned number,
    whatever identifier it carried.

    That is what makes it useful and what makes it dangerous. Komalika Bari was
    issued two numbers by the register, and a third could appear tomorrow; no
    rule written against AAI-7845 would catch it, and her record would split
    again. A pin catches it in advance.

    The cost is that a genuinely different archer of the same name would be
    swallowed by it. So a pin is added only where somebody has decided that
    risk is worth taking for a specific person, and an override of a *different*
    printed number is always reported - see :meth:`DatabaseLoader.resolve_athlete`.
    It is never inferred, and never applied to a common name.

    Returned keyed on ``name_key`` so word order cannot make a pin miss.
    """
    if not _IDENTITY_PINS_FILE.exists():
        return {}
    out: dict[str, str] = {}
    with _IDENTITY_PINS_FILE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # the header row is a column name, not a rule
        for row in reader:
            if len(row) >= 2 and row[0].strip() and not row[0].startswith("#"):
                out[name_key(row[0])] = row[1].strip().upper()
    return out


def load_excluded_names() -> set[str]:
    """Name values that are not people - state and club headings read as names."""
    if not _EXCLUDED_NAMES_FILE.exists():
        return set()
    out: set[str] = set()
    with _EXCLUDED_NAMES_FILE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # the header row is a column name, not a rule
        for row in reader:
            if row and row[0].strip() and not row[0].startswith("#"):
                out.add(normalized_name(row[0]))
    return out


def read_sheet(path: Path, sheet: str | None = None) -> Iterator[dict[str, Any]]:
    """Stream a worksheet as dicts keyed by its header row."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
        rows = worksheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, [])]
        for row in rows:
            yield dict(zip(header, row))
    finally:
        workbook.close()


# ---------------------------------------------------------------------- report


@dataclass
class LoadReport:
    """What one load did, and what it could not do."""

    steps: dict[str, dict[str, int]] = field(default_factory=dict)
    issues: list[tuple[str, str, str]] = field(default_factory=list)

    def record(self, step: str, *, read: int, loaded: int, skipped: int = 0) -> None:
        self.steps[step] = {"read": read, "loaded": loaded, "skipped": skipped}

    def issue(self, severity: str, code: str, message: str) -> None:
        self.issues.append((severity, code, message))

    def lines(self) -> list[str]:
        out = []
        for step, counts in self.steps.items():
            line = f"  {step:<26} read {counts['read']:>6}  loaded {counts['loaded']:>6}"
            if counts["skipped"]:
                line += f"  skipped {counts['skipped']:>5}"
            out.append(line)
        return out


# ---------------------------------------------------------------------- loader


def _anchor_values() -> tuple[int, ...]:
    """The rating anchors currently in force, highest first."""
    from benchmarks.rules import RANKS, RANK_ANCHORS
    return tuple(RANK_ANCHORS[rank] for rank in RANKS)


class DatabaseLoader:
    """Loads every workbook into an already-migrated database."""

    def __init__(self, conn: psycopg.Connection, settings: Settings) -> None:
        self._conn = conn
        self._paths = settings.paths
        self._report = LoadReport()
        self._excluded = load_excluded_names()
        self._aliases = load_confirmed_aliases()
        self._retired_ids = load_roster_duplicates()
        self._pins = load_identity_pins()
        # Names whose pin has already been reported as overriding a
        # different printed number, so one archer is not reported once per
        # row of every document they appear in.
        self._pins_reported: set[tuple[str, str]] = set()
        self._load_run_id: int | None = None
        # aai_id -> athlete_id, and name_key -> [athlete_id], both filled as we go
        # so a 21,000-row sheet does not issue 21,000 lookups.
        self._by_aai: dict[str, int] = {}
        self._by_name_key: dict[str, set[int]] = {}
        # The name the athlete holding each id is filed under, and the extra
        # athletes created when an id turned out to name more than one archer.
        self._aai_names: dict[str, str] = {}
        self._split: dict[tuple[str, str], int] = {}
        # (event, athlete, round) already loaded, and the name it was
        # printed under, so a clash can be reported rather than absorbed.
        self._seen_qual: dict[tuple[int, int, int], str] = {}
        self._competitions: dict[tuple[str, str, date | None], int] = {}
        self._events: dict[tuple[int, str, str, str, int], int] = {}
        self._documents: dict[str, int] = {}
        # (event, lower name) already reported as unresolvable in a round robin
        # pool, so the same archer is not reported once per match line.
        self._rr_unresolved: set[tuple[int, str]] = set()
        # athlete_id -> the Khelo India code their rows printed. Applied at
        # the end of the load, so an archer matched to a real AAI id keeps
        # the code as an alternate identifier rather than losing it.
        self._kids: dict[int, str] = {}

    # -- infrastructure ----------------------------------------------------

    def _begin_run(self, source: str) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into load_runs (source) values (%s) returning load_run_id",
                (source,),
            )
            self._load_run_id = cur.fetchone()["load_run_id"]

    def _finish_run(self, succeeded: bool, notes: str = "") -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "update load_runs set finished_at = now(), succeeded = %s, notes = %s "
                "where load_run_id = %s",
                (succeeded, notes[:2000], self._load_run_id),
            )

    def _record_issues(self) -> None:
        if not self._report.issues:
            return
        with self._conn.cursor() as cur:
            cur.executemany(
                "insert into data_quality_issues (severity, code, message) "
                "values (%s, %s, %s)",
                self._report.issues,
            )

    def _prime_caches(self) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "select athlete_id, aai_id, name_key, display_name from athletes"
            )
            for row in cur.fetchall():
                if row["aai_id"]:
                    self._by_aai[row["aai_id"]] = row["athlete_id"]
                    self._aai_names[row["aai_id"]] = row["display_name"]
                self._by_name_key.setdefault(row["name_key"], set()).add(row["athlete_id"])

    # -- documents ---------------------------------------------------------

    def _document_id(self, row: dict) -> int | None:
        """Get or create the source document a row came from."""
        filename = clean_text(row.get("source_file"))
        if not filename:
            return None
        sha = clean_text(row.get("source_sha256"))
        cache_key = sha or filename
        if cache_key in self._documents:
            return self._documents[cache_key]

        extracted = row.get("extracted_at")
        with self._conn.cursor() as cur:
            if sha:
                cur.execute(
                    "insert into source_documents (filename, sha256, extracted_at, run_id) "
                    "values (%s, %s, %s, %s) "
                    "on conflict (sha256) do update set filename = excluded.filename "
                    "returning source_document_id",
                    (filename, sha, extracted, clean_text(row.get("run_id"))),
                )
            else:
                cur.execute(
                    "select source_document_id from source_documents where filename = %s",
                    (filename,),
                )
                found = cur.fetchone()
                if found:
                    self._documents[cache_key] = found["source_document_id"]
                    return found["source_document_id"]
                cur.execute(
                    "insert into source_documents (filename, extracted_at, run_id) "
                    "values (%s, %s, %s) returning source_document_id",
                    (filename, extracted, clean_text(row.get("run_id"))),
                )
            document_id = cur.fetchone()["source_document_id"]
        self._documents[cache_key] = document_id
        return document_id

    # -- athletes ----------------------------------------------------------

    def _is_excluded(self, name: str | None) -> bool:
        return bool(name) and normalized_name(name) in self._excluded

    def resolve_athlete(
        self, aai_id: str | None, name: str | None, gender: str | None = None
    ) -> int | None:
        """The athlete_id for this identity, creating one where that is safe.

        Returns ``None`` when the name is not a person, or when the name alone
        matches more than one athlete - an ambiguous name gets no identifier
        rather than being filed under a guess.
        """
        aai_id = clean_text(aai_id)
        name = clean_text(name)
        if not name or self._is_excluded(name):
            return None
        # A number the register retired resolves to the one that survived it,
        # so an archer holding two roster records keeps one set of results
        # whichever number a document printed.
        if aai_id:
            aai_id = self._retired_ids.get(aai_id.upper(), aai_id)

        # An archer pinned to one number keeps it whatever this row printed.
        # The override is reported when the row carried a *different* number:
        # that is either a fresh duplicate in the register or a misprint, and
        # both are worth somebody seeing rather than absorbing in silence.
        pinned = self._pins.get(name_key(name))
        if pinned and pinned != (aai_id or "").upper():
            if aai_id:
                key = (pinned, aai_id.upper())
                if key not in self._pins_reported:
                    self._pins_reported.add(key)
                    self._report.issue(
                        "warning", "identity_pin_overrode_id",
                        f"'{name}' is pinned to {pinned}; a row printed "
                        f"{aai_id} instead and was filed under the pin. Check "
                        f"whether {aai_id} is a new duplicate in the register "
                        "or a misprint on the document.",
                    )
            aai_id = pinned

        if aai_id:
            existing = self._by_aai.get(aai_id)
            if existing:
                return self._resolve_under_id(aai_id, existing, name, gender)
            return self._create_athlete(aai_id, name, gender)

        key = name_key(name)
        candidates = self._by_name_key.get(key, set())
        if len(candidates) == 1:
            return next(iter(candidates))
        if len(candidates) > 1:
            return None  # ambiguous: two archers share this name
        return self._create_athlete(None, name, gender)

    def _resolve_under_id(
        self, aai_id: str, existing: int, name: str, gender: str | None
    ) -> int:
        """Handle a name arriving under an AAI id that already belongs to someone.

        Most differing spellings under one id are the same archer, and
        :func:`same_person` is the project's definition of that. Where it says
        the two are *not* the same, the id names two people - which happens in
        this corpus - and the second archer gets their own athlete row without an
        id, because ``aai_id`` is unique and only one of them can hold it.

        The alternative, letting the second archer resolve to the first, loses
        their results outright: both rows would carry one athlete_id and the
        unique constraint on (event, athlete, round) would reject the second.
        A wrongly merged archer is recoverable; a discarded result is not.
        """
        held = self._aai_names.get(aai_id)
        if held is None or same_person(held, name):
            return existing
        if (aai_id, name_key(name)) in self._aliases:
            # A person has confirmed this spelling is this archer. Without
            # this the same damaged name is reported every single load and
            # the decision has nowhere to live.
            return existing

        key = (aai_id, name_key(name))
        if key in self._split:
            return self._split[key]

        athlete_id = self._create_athlete(None, name, gender)
        self._split[key] = athlete_id
        self._report.issue(
            "warning",
            "shared_aai_id",
            f"{aai_id} is used by both '{held}' and '{name}'. '{name}' was given "
            f"a separate athlete record (athlete_id {athlete_id}) with no AAI id, "
            "so their results are kept. One of the two ids is wrong in the source.",
        )
        return athlete_id

    def _create_athlete(
        self, aai_id: str | None, name: str, gender: str | None
    ) -> int:
        key = name_key(name)
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into athletes (aai_id, display_name, normalized_name, "
                "name_key, gender) values (%s, %s, %s, %s, %s) "
                "on conflict (aai_id) do update set display_name = athletes.display_name "
                "returning athlete_id",
                (aai_id, name, normalized_name(name), key, clean_text(gender)),
            )
            athlete_id = cur.fetchone()["athlete_id"]
        if aai_id:
            self._by_aai[aai_id] = athlete_id
            self._aai_names.setdefault(aai_id, name)
        self._by_name_key.setdefault(key, set()).add(athlete_id)
        self._add_alias(athlete_id, name, "result")
        return athlete_id

    def _add_alias(self, athlete_id: int, name: str, source: str) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into athlete_aliases (athlete_id, alias, normalized_name, "
                "name_key, source) values (%s, %s, %s, %s, %s) "
                "on conflict (athlete_id, alias, source) do update "
                "set last_seen = now()",
                (athlete_id, name, normalized_name(name), name_key(name), source),
            )

    def load_profiles(self) -> None:
        """The athlete roster. Loaded first, so results attach to real people."""
        path = self._paths.player_profile_path
        if not path.exists():
            self._report.record("profiles", read=0, loaded=0)
            return

        read = loaded = skipped = 0
        for row in read_sheet(path):
            read += 1
            aai_id = clean_text(row.get("aai_member_id"))
            name = clean_text(row.get("player_name"))
            if not aai_id or not name:
                skipped += 1
                continue
            # The register's own duplicate. Skipped rather than loaded: it
            # would become a second athlete with the same name, date of birth
            # and photograph as the archer it duplicates, and any document
            # printing the retired number would file results against it.
            if aai_id.upper() in self._retired_ids:
                skipped += 1
                continue
            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into athletes (aai_id, display_name, normalized_name, "
                    "name_key, gender, date_of_birth, state_association, "
                    "association_name, playing_category, profile_image, "
                    "in_profile_master, is_provisional) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, true, %s) "
                    "on conflict (aai_id) do update set "
                    "  display_name = excluded.display_name, "
                    "  gender = coalesce(excluded.gender, athletes.gender), "
                    "  date_of_birth = coalesce(excluded.date_of_birth, athletes.date_of_birth), "
                    "  state_association = coalesce(excluded.state_association, athletes.state_association), "
                    "  association_name = coalesce(excluded.association_name, athletes.association_name), "
                    "  playing_category = coalesce(excluded.playing_category, athletes.playing_category), "
                    "  profile_image = coalesce(excluded.profile_image, athletes.profile_image), "
                    "  in_profile_master = true, "
                    "  is_provisional = excluded.is_provisional "
                    "returning athlete_id",
                    (
                        aai_id, name, normalized_name(name), name_key(name),
                        clean_text(row.get("gender")),
                        parse_date(row.get("dob")),
                        clean_text(row.get("state_association")),
                        clean_text(row.get("association_name")),
                        clean_text(row.get("playing_category")),
                        clean_text(row.get("profile_image")),
                        str(aai_id).startswith("PROV-"),
                    ),
                )
                athlete_id = cur.fetchone()["athlete_id"]
            self._by_aai[aai_id] = athlete_id
            self._aai_names[aai_id] = name
            self._by_name_key.setdefault(name_key(name), set()).add(athlete_id)
            self._add_alias(athlete_id, name, "profile")
            loaded += 1
        self._report.record("profiles", read=read, loaded=loaded, skipped=skipped)

    # -- competitions and events -------------------------------------------

    def _competition_id(
        self,
        name: str,
        comp_date: date | None,
        *,
        scope: str = "national",
        venue: str | None = None,
        document_id: int | None = None,
        wa_id: str | None = None,
    ) -> int:
        key = (scope, name, comp_date)
        if key in self._competitions:
            return self._competitions[key]
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into competitions (scope, name, comp_date, venue, season, "
                "source_document_id, wa_competition_id) "
                "values (%s,%s,%s,%s,%s,%s,%s) "
                "on conflict (scope, name, comp_date) do update set "
                "  venue = coalesce(competitions.venue, excluded.venue), "
                "  wa_competition_id = coalesce(competitions.wa_competition_id, "
                "                              excluded.wa_competition_id) "
                "returning competition_id",
                (scope, name, comp_date, venue, season_of(comp_date), document_id, wa_id),
            )
            competition_id = cur.fetchone()["competition_id"]
        self._competitions[key] = competition_id
        return competition_id

    def _event_id(
        self, competition_id: int, bow: str, gender: str, level: str, distance: int
    ) -> int:
        key = (competition_id, bow, gender, level, distance)
        if key in self._events:
            return self._events[key]
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into events (competition_id, bow_style, gender, age_level, "
                "distance_m) values (%s,%s,%s,%s,%s) "
                "on conflict (competition_id, bow_style, gender, age_level, distance_m) "
                "do update set competition_id = excluded.competition_id "
                "returning event_id",
                (competition_id, bow, gender, level, distance),
            )
            event_id = cur.fetchone()["event_id"]
        self._events[key] = event_id
        return event_id

    def load_competitions(self) -> None:
        """The competition register: one row per tournament, with its type."""
        path = self._paths.competition_master_excel_path
        if not path.exists():
            self._report.record("competitions", read=0, loaded=0)
            return

        read = loaded = skipped = 0
        for row in read_sheet(path, "Competitions"):
            read += 1
            name = clean_text(row.get("Comp_Name"))
            comp_date = parse_date(row.get("Comp_Date"))
            if not name:
                skipped += 1
                continue
            document_id = self._document_id(row)
            competition_id = self._competition_id(
                name, comp_date, venue=clean_text(row.get("Venue")),
                document_id=document_id,
            )
            with self._conn.cursor() as cur:
                cur.execute(
                    "update competitions set competition_type = %s, pages = %s, "
                    "bracket_pages = %s, draw_check = %s, "
                    "source_document_id = coalesce(source_document_id, %s) "
                    "where competition_id = %s",
                    (
                        clean_text(row.get("Comp Type")),
                        parse_int(row.get("Pages")),
                        parse_int(row.get("Bracket Pages")),
                        clean_text(row.get("Draw Check")),
                        document_id,
                        competition_id,
                    ),
                )
            loaded += 1
        self._report.record("competitions", read=read, loaded=loaded, skipped=skipped)

    # -- qualification ------------------------------------------------------

    def load_qualification(self) -> None:
        """National qualification results."""
        self._load_qualification_sheet(
            self._paths.master_excel_path, "Master", scope="national", step="qualification"
        )

    # `load_international` was here. It read Master_Results_International.xlsx -
    # Indian qualification scores from 20 competitions, scraped before the full
    # World Archery harvest existed - and wrote them into `competitions`,
    # `events` and `qualification_results` under scope 'international'.
    #
    # Retired on 2026-08-22. All 20 of those competitions are in the
    # `wa_*` archive, which holds 218 of them with every nation's results, the
    # brackets, the final placings and every arrow. Keeping both meant the same
    # competition appeared twice in two shapes, and any query spanning the
    # archives counted it twice.
    #
    # It also filled `athletes.wa_player_id`. That is now carried from
    # `wa_athletes.aai_id` by `database/wa_links.py`, which build_database.py
    # runs after every load, so the roster keeps the column without the national
    # loader depending on an international file.

    def _load_qualification_sheet(
        self, path: Path, sheet: str, *, scope: str, step: str
    ) -> None:
        if not path.exists():
            self._report.record(step, read=0, loaded=0)
            return

        read = loaded = skipped = 0
        batch: list[tuple] = []
        for row in read_sheet(path, sheet):
            read += 1
            # Document-level marker rows carry no result.
            record_type = clean_text(row.get("record_type"))
            if record_type and record_type not in {"Results"}:
                skipped += 1
                continue

            name = clean_text(row.get("Name"))
            total = parse_int(row.get("Total"))
            comp_name = clean_text(row.get("Comp_Name"))
            comp_date = parse_date(row.get("Comp_Date"))
            bow = clean_text(row.get("Event Name"))
            gender = clean_text(row.get("Gender"))
            level = clean_text(row.get("Event Level"))
            distance = parse_distance(row.get("Event Distance"))

            # A missing total used to disqualify the row. That was right while
            # every round had two distances and a blank total meant a misread;
            # it is wrong for a half round, where the total is absent by
            # design. The score is what must be present now - a row with
            # neither a total nor a first distance carries no result at all.
            score_1_present = parse_int(row.get("Score 1")) is not None
            if (not all([name, comp_name, bow, gender, level, distance])
                    or (total is None and not score_1_present)):
                skipped += 1
                continue
            if self._is_excluded(name):
                skipped += 1
                continue

            athlete_id = self.resolve_athlete(row.get("AAI_ID"), name, gender)
            if athlete_id is None:
                skipped += 1
                self._report.issue(
                    "warning", "unresolved_athlete",
                    f"{step}: '{name}' at {comp_name} could not be resolved to one "
                    "athlete; the row was not loaded",
                )
                continue

            wa_player = clean_text(row.get("wa_player_id"))
            if wa_player:
                with self._conn.cursor() as cur:
                    cur.execute(
                        "update athletes set wa_player_id = coalesce(wa_player_id, %s) "
                        "where athlete_id = %s",
                        (wa_player, athlete_id),
                    )

            document_id = self._document_id(row)
            competition_id = self._competition_id(
                comp_name, comp_date, scope=scope,
                venue=clean_text(row.get("Venue")),
                document_id=document_id,
                wa_id=clean_text(row.get("wa_competition_id")),
            )
            event_id = self._event_id(competition_id, bow, gender, level, distance)

            kid = clean_text(row.get("KID"))
            if kid:
                self._kids[athlete_id] = kid.upper()

            round_no = parse_int(row.get("Round")) or 1
            # The unique constraint would absorb a repeat silently, and a row
            # that vanishes without a reason is exactly what this module claims
            # not to do. Check first, so the clash can name both archers.
            seen_key = (event_id, athlete_id, round_no)
            if seen_key in self._seen_qual:
                skipped += 1
                held = self._seen_qual[seen_key]
                self._report.issue(
                    "warning", "duplicate_entry",
                    f"{step}: {comp_name} {bow} {gender} {level} round {round_no} "
                    f"already holds a score for this athlete (as '{held}'); the "
                    f"row printed as '{name}' was not loaded",
                )
                continue
            self._seen_qual[seen_key] = name

            # A round with a first distance and no second is a half round -
            # Bokaro 2026 lost its second to weather. It is stored, because it
            # happened, with no total: `total` is what every average reads, and
            # a 340 sitting there would pass for a 720 everywhere downstream.
            score_1 = parse_int(row.get("Score 1"))
            score_2 = parse_int(row.get("Score 2"))
            distances = 1 if (score_1 is not None and score_2 is None) else 2
            batch.append((
                event_id, athlete_id, round_no,
                score_1, score_2,
                None if distances == 1 else total,
                name, document_id, self._load_run_id, distances,
                # Printed, never derived. Absent stays absent: a blank here
                # means the document did not print one, not that the archer
                # placed nowhere.
                parse_int(row.get("Rank")),
                parse_int(row.get("X")),
                parse_int(row.get("Tens")),
                parse_int(row.get("Shoot Off")),
            ))
            if len(batch) >= 1000:
                loaded += self._flush_qualification(batch)
                batch.clear()

        if batch:
            loaded += self._flush_qualification(batch)
        # Rows absorbed by the unique constraint (a reprinted page) are skips
        # too, so skipped is derived rather than counted twice.
        self._report.record(step, read=read, loaded=loaded, skipped=read - loaded)

    def _flush_qualification(self, batch: Sequence[tuple]) -> int:
        """Insert a batch, letting the unique constraint absorb reprinted rows."""
        with self._conn.cursor() as cur:
            cur.executemany(
                "insert into qualification_results (event_id, athlete_id, round_no, "
                "score_1, score_2, total, name_as_printed, source_document_id, "
                "load_run_id, distances_recorded, printed_rank, x_count, "
                "ten_count, shoot_off_arrow) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "on conflict (event_id, athlete_id, round_no) do nothing",
                batch,
            )
            return max(cur.rowcount or 0, 0)

    # -- eliminations -------------------------------------------------------

    def load_eliminations(self) -> None:
        """Match play, and the final placings that came out of it."""
        path = self._paths.elimination_master_excel_path
        if not path.exists():
            self._report.record("elimination matches", read=0, loaded=0)
            return

        read = loaded = skipped = 0
        for row in read_sheet(path, "Matches"):
            read += 1
            comp_name = clean_text(row.get("Comp_Name"))
            bow = clean_text(row.get("Event Name"))
            gender = clean_text(row.get("Gender"))
            level = clean_text(row.get("Event Level"))
            distance = parse_distance(row.get("Event Distance"))
            round_label = clean_text(row.get("Round"))
            archer1 = clean_text(row.get("archer1"))
            archer2 = clean_text(row.get("archer2"))

            if not all([comp_name, bow, gender, level, distance, round_label, archer1, archer2]):
                skipped += 1
                continue
            if archer1.lower() == archer2.lower():
                skipped += 1
                self._report.issue(
                    "error", "self_match",
                    f"{comp_name}: '{archer1}' recorded against themselves in "
                    f"{round_label}; the row was not loaded",
                )
                continue
            if self._is_excluded(archer1) or self._is_excluded(archer2):
                skipped += 1
                self._report.issue(
                    "error", "non_person_in_match",
                    f"{comp_name}: '{archer1}' vs '{archer2}' in {round_label} names "
                    "something that is not a person; the row was not loaded",
                )
                continue

            comp_date = parse_date(row.get("Comp_Date"))
            document_id = self._document_id(row)
            competition_id = self._competition_id(
                comp_name, comp_date, venue=clean_text(row.get("Venue")),
                document_id=document_id,
            )
            event_id = self._event_id(competition_id, bow, gender, level, distance)

            athlete1 = self.resolve_athlete(row.get("aai-id1"), archer1, gender)
            athlete2 = self.resolve_athlete(row.get("aai-id2"), archer2, gender)
            winner_name = clean_text(row.get("winner"))
            winner_id = self.resolve_athlete(row.get("aai-winner"), winner_name, gender)
            # The winner must be one of the two who played; where the id does not
            # line up, the name still records who won.
            if winner_id is not None and winner_id not in {athlete1, athlete2}:
                winner_id = None

            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into elimination_matches (event_id, round, athlete1_id, "
                    "athlete1_name, athlete2_id, athlete2_name, score_1, score_2, "
                    "went_to_shoot_off, shoot_off_1, shoot_off_2, winner_athlete_id, "
                    "winner_name, source_document_id, load_run_id) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "on conflict do nothing",
                    (
                        event_id, round_label, athlete1, archer1, athlete2, archer2,
                        parse_int(row.get("score 1")), parse_int(row.get("score 2")),
                        (clean_text(row.get("shoot-off")) or "No").lower() == "yes",
                        clean_text(row.get("shoot-off archer1")),
                        clean_text(row.get("shoot-off archer2")),
                        winner_id, winner_name, document_id, self._load_run_id,
                    ),
                )
                if cur.rowcount:
                    loaded += 1
                else:
                    skipped += 1
                    self._report.issue(
                        "warning", "duplicate_match",
                        f"{comp_name}: '{archer1}' vs '{archer2}' in {round_label} "
                        "was already recorded; the repeat was not loaded",
                    )
        self._report.record("elimination matches", read=read, loaded=loaded, skipped=skipped)
        self._load_final_ranks(path)

    def _load_final_ranks(self, path: Path) -> None:
        read = loaded = skipped = 0
        for row in read_sheet(path, "Final Ranks"):
            read += 1
            comp_name = clean_text(row.get("Comp_Name"))
            bow = clean_text(row.get("Event Name"))
            gender = clean_text(row.get("Gender"))
            level = clean_text(row.get("Event Level"))
            distance = parse_distance(row.get("Event Distance"))
            athlete_name = clean_text(row.get("Athlete Name"))
            position = parse_int(row.get("Position"))

            if not all([comp_name, bow, gender, level, distance, athlete_name]) or not position:
                skipped += 1
                continue
            if self._is_excluded(athlete_name):
                skipped += 1
                continue

            comp_date = parse_date(row.get("Comp_Date"))
            document_id = self._document_id(row)
            competition_id = self._competition_id(
                comp_name, comp_date, venue=clean_text(row.get("Venue")),
                document_id=document_id,
            )
            event_id = self._event_id(competition_id, bow, gender, level, distance)
            athlete_id = self.resolve_athlete(row.get("AAI ID"), athlete_name, gender)

            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into final_ranks (event_id, athlete_id, athlete_name, "
                    "position, medal, page, source_document_id, load_run_id) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
                    (
                        event_id, athlete_id, athlete_name, position,
                        clean_text(row.get("Medal")), parse_int(row.get("Page")),
                        document_id, self._load_run_id,
                    ),
                )
                if cur.rowcount:
                    loaded += 1
                else:
                    skipped += 1
                    # A placing the database already holds for this archer. Said
                    # out loud, because a silent skip is how a same-name archer's
                    # placing went missing at the 41st Sub-Junior Nationals.
                    self._report.issue(
                        "warning", "final_rank_duplicate",
                        f"{comp_name} - {bow} {gender} {level}: '{athlete_name}' "
                        f"at {position} not loaded; this event already holds a "
                        "placing for that archer.",
                    )
        self._report.record("final ranks", read=read, loaded=loaded, skipped=skipped)

    # -- round robin --------------------------------------------------------

    def load_round_robin(self) -> None:
        """The Event-2 pools the selection trials shoot after qualification.

        Both sheets hang off the same ``events`` rows the qualification scores
        do, because a round robin is another thing that happened in the same
        category at the same competition - not a separate competition and not a
        bracket.
        """
        path = self._paths.round_robin_master_excel_path
        if not path.exists():
            self._report.record("round robin", read=0, loaded=0)
            self._report.record("round robin standings", read=0, loaded=0)
            return

        # (event_id, lower name) -> played, won, score, arrows. Accumulated from
        # the match lines so the standings can be checked against them.
        tally: dict[tuple[int, str], list[int]] = {}
        read = loaded = skipped = 0

        for row in read_sheet(path, "Round Robin"):
            read += 1
            placing = self._round_robin_context(row)
            if placing is None:
                skipped += 1
                continue
            event_id, name, gender = placing

            match_no = parse_int(row.get("Match No"))
            score = parse_int(row.get("Score"))
            if match_no is None or score is None:
                skipped += 1
                continue

            athlete_id = self._round_robin_athlete(row, event_id, name, gender)
            won = clean_text(row.get("Won"))
            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into round_robin_matches (event_id, athlete_id, "
                    "athlete_name, unit, match_no, score, arrows, arrow_average, "
                    "bonus_penalty, match_point, won, page, source_document_id, "
                    "load_run_id) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "on conflict do nothing",
                    (
                        event_id, athlete_id, name, clean_text(row.get("Unit")),
                        match_no, score, parse_int(row.get("Arrows")),
                        parse_number(row.get("Arrow Average")),
                        parse_number(row.get("Bonus/Penalty")),
                        parse_number(row.get("Match Point")),
                        {"yes": True, "no": False}.get((won or "").lower()),
                        parse_int(row.get("Page")),
                        self._document_id(row), self._load_run_id,
                    ),
                )
                if not cur.rowcount:
                    skipped += 1
                    self._report.issue(
                        "warning", "duplicate_round_robin_match",
                        f"round robin: '{name}' already has a score for match "
                        f"{match_no} of this pool; the repeat was not loaded",
                    )
                    continue
            loaded += 1

            counts = tally.setdefault((event_id, name.casefold()), [0, 0, 0, 0])
            counts[0] += 1
            counts[1] += 1 if (won or "").lower() == "yes" else 0
            counts[2] += score
            counts[3] += parse_int(row.get("Arrows")) or 0

        self._report.record("round robin", read=read, loaded=loaded, skipped=skipped)
        self._load_round_robin_standings(path, tally)

    def _load_round_robin_standings(
        self, path: Path, tally: dict[tuple[int, str], list[int]]
    ) -> None:
        read = loaded = skipped = 0
        for row in read_sheet(path, "Round Robin Standings"):
            read += 1
            placing = self._round_robin_context(row)
            if placing is None:
                skipped += 1
                continue
            event_id, name, gender = placing

            athlete_id = self._round_robin_athlete(row, event_id, name, gender)
            played = parse_int(row.get("Matches Played"))
            won = parse_int(row.get("Matches Won"))
            total = parse_int(row.get("Total Score"))
            arrows = parse_int(row.get("Total Arrows"))
            average = parse_number(row.get("Arrow Average"))

            counted = tally.get((event_id, name.casefold()))
            if counted and [played, won, total, arrows] != counted:
                self._report.issue(
                    "warning", "standings_disagree_with_matches",
                    f"round robin: the pool table gives '{name}' "
                    f"{played} played / {won} won / {total} score / {arrows} "
                    f"arrows, but their match lines add up to "
                    f"{counted[0]} / {counted[1]} / {counted[2]} / {counted[3]}. "
                    "The printed table is stored as it stands.",
                )
            # A pool table that prints 9868.3 for 9.8683 has lost its decimal
            # point. Reported rather than corrected: the arithmetic that would
            # fix it is obvious here and would not be on the next document.
            if average is not None and arrows and total is not None:
                expected = total / arrows
                if abs(average - expected) > 0.01:
                    self._report.issue(
                        "warning", "implausible_arrow_average",
                        f"round robin: '{name}' has a printed arrow average of "
                        f"{average}, but {total} over {arrows} arrows is "
                        f"{expected:.4f}. Stored as printed.",
                    )

            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into round_robin_standings (event_id, athlete_id, "
                    "athlete_name, unit, matches_played, matches_won, total_score, "
                    "total_arrows, arrow_average, arrow_average_rank, "
                    "arrow_average_point, bonus_penalty_total, match_points, "
                    "event_2_total_points, event_2_rank, page, source_document_id, "
                    "load_run_id) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
                    "%s,%s,%s,%s,%s) on conflict do nothing",
                    (
                        event_id, athlete_id, name, clean_text(row.get("Unit")),
                        played, won, total, arrows, average,
                        parse_int(row.get("Arrow Average Rank")),
                        parse_number(row.get("Arrow Average Point")),
                        parse_number(row.get("Bonus/Penalty Total")),
                        parse_number(row.get("Match Points")),
                        parse_number(row.get("Event-2 Total Points")),
                        parse_int(row.get("Event-2 Rank")),
                        parse_int(row.get("Page")),
                        self._document_id(row), self._load_run_id,
                    ),
                )
                loaded += 1 if cur.rowcount else 0
                skipped += 0 if cur.rowcount else 1
        self._report.record(
            "round robin standings", read=read, loaded=loaded, skipped=skipped
        )

    def _round_robin_context(self, row: dict) -> tuple[int, str, str] | None:
        """The event a round robin row belongs to, its archer and their gender.

        ``None`` where the row does not describe a person shooting a category -
        a blank line, or a state name read into the archer column.
        """
        name = clean_text(row.get("Name"))
        comp_name = clean_text(row.get("Comp_Name"))
        bow = clean_text(row.get("Event Name"))
        gender = clean_text(row.get("Gender"))
        level = clean_text(row.get("Event Level"))
        distance = parse_distance(row.get("Event Distance"))
        if not all([name, comp_name, bow, gender, level, distance]):
            return None
        if self._is_excluded(name):
            return None

        competition_id = self._competition_id(
            comp_name, parse_date(row.get("Comp_Date")),
            venue=clean_text(row.get("Venue")),
            document_id=self._document_id(row),
        )
        return self._event_id(competition_id, bow, gender, level, distance), name, gender

    def _round_robin_athlete(
        self, row: dict, event_id: int, name: str, gender: str
    ) -> int | None:
        """Resolve the archer, reporting the ones the roster cannot settle.

        The pool sheets print no AAI numbers of their own, so most rows arrive
        with an id filled in by hand and a few with nothing. A name that matches
        two archers keeps no identifier - the row is still loaded, because the
        score was shot either way.

        Reported once per archer per pool rather than once per row: an archer
        shoots eleven matches and appears again in the standings, and twelve
        copies of the same sentence is not twelve findings.
        """
        athlete_id = self.resolve_athlete(row.get("AAI_ID"), name, gender)
        if athlete_id is not None:
            return athlete_id
        key = (event_id, name.casefold())
        if key in self._rr_unresolved:
            return None
        self._rr_unresolved.add(key)
        self._report.issue(
            "warning", "unresolved_athlete",
            f"round robin: '{name}' ({clean_text(row.get('Unit')) or 'no unit'}) at "
            f"{clean_text(row.get('Comp_Name'))} matches more than one archer; "
            "their rows were loaded with no identifier",
        )
        return None

    # -- benchmarks ---------------------------------------------------------

    def load_trial_standings(self) -> None:
        """The combined standing each selection trial finishes on.

        Hangs off the same ``events`` rows the qualification scores do: the
        standing is another thing that happened in the same category at the same
        competition, not a separate competition and not a bracket.

        Deliberately *not* written into ``final_ranks``. A trial already has an
        elimination podium there, and this is a different ordering of the same
        event; both are true and they disagree about who came first.
        """
        path = self._paths.trial_standings_master_excel_path
        if not path.exists():
            self._report.record("trial standings", read=0, loaded=0)
            return

        read = loaded = skipped = 0
        for row in read_sheet(path, "Trial Standings"):
            read += 1
            placing = self._round_robin_context(row)
            if placing is None:
                skipped += 1
                continue
            event_id, name, gender = placing

            rank = parse_int(row.get("Rank"))
            total = parse_number(row.get("Total Points"))
            if rank is None or total is None:
                skipped += 1
                continue

            athlete_id = self.resolve_athlete(row.get("AAI_ID"), name, gender)
            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into trial_standings (event_id, athlete_id, "
                    "athlete_name, unit, rank, rank_as_printed, selected, "
                    "event_1_points, event_2_points, event_3_points, "
                    "total_points, page, source_document_id, load_run_id) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "on conflict do nothing",
                    (
                        event_id, athlete_id, name, clean_text(row.get("Unit")),
                        rank, clean_text(row.get("Rank As Printed")),
                        clean_text(row.get("Selected")) == "Y",
                        parse_number(row.get("Event-1 Points")),
                        parse_number(row.get("Event-2 Points")),
                        parse_number(row.get("Event-3 Points")),
                        total, parse_int(row.get("Page")),
                        self._document_id(row), self._load_run_id,
                    ),
                )
                if not cur.rowcount:
                    skipped += 1
                    continue
            loaded += 1

        self._report.record("trial standings", read=read, loaded=loaded,
                            skipped=skipped)

    def load_benchmarks(self) -> None:
        """The world-class anchors, wide in the workbook and long in here."""
        path = PROJECT_ROOT / "Results" / "Benchmarks_Generated.xlsx"
        if not path.exists():
            self._report.record("benchmarks", read=0, loaded=0)
            return

        with self._conn.cursor() as cur:
            cur.execute(
                "insert into benchmark_runs (source, categories) values (%s, %s)",
                (path.name, 12),
            )

        read = loaded = skipped = 0
        codes: dict[str, str] = {}
        with self._conn.cursor() as cur:
            cur.execute("select category_code, label from benchmark_categories")
            codes = {row["label"]: row["category_code"] for row in cur.fetchall()}

        for row in read_sheet(path, "Sheet1"):
            read += 1
            label = clean_text(row.get("Benchmark"))
            code = codes.get(label or "")
            if not code:
                skipped += 1
                continue
            for measure in ("P", "A", "F"):
                # From the rules, not typed out. The scale changed once
                # already - 95 became 75 and moved from second place to
                # eighth - and a list here would have kept loading a column
                # the workbook no longer has while silently dropping one it
                # does.
                for anchor in _anchor_values():
                    value = row.get(f"{measure}({anchor})")
                    if value is None:
                        continue
                    with self._conn.cursor() as cur:
                        cur.execute(
                            "insert into benchmark_anchors (category_code, measure, "
                            "anchor, score) values (%s,%s,%s,%s) "
                            "on conflict (category_code, measure, anchor) "
                            "do update set score = excluded.score",
                            (code, measure, anchor, float(value)),
                        )
                    loaded += 1
        self._report.record("benchmarks", read=read, loaded=loaded, skipped=skipped)

        samples = 0
        for row in read_sheet(path, "Sample Detail"):
            code = clean_text(row.get("Category Code"))
            rank = parse_int(row.get("Rank"))
            anchor = parse_int(row.get("Rating Anchor"))
            if not code or rank is None or anchor is None:
                continue
            with self._conn.cursor() as cur:
                cur.execute(
                    "insert into benchmark_samples (category_code, rank, anchor, "
                    "scores_used, scores, short_sample) values (%s,%s,%s,%s,%s,%s) "
                    "on conflict (category_code, rank, anchor) do update set "
                    "  scores_used = excluded.scores_used, scores = excluded.scores, "
                    "  short_sample = excluded.short_sample",
                    (
                        code, rank, anchor,
                        parse_int(row.get("Scores Used")) or 0,
                        clean_text(row.get("Scores (newest first)")),
                        (clean_text(row.get("Short Sample")) or "no").lower() == "yes",
                    ),
                )
            samples += 1
        self._report.record("benchmark samples", read=samples, loaded=samples)

    # -- orchestration ------------------------------------------------------

    def _apply_kids(self) -> None:
        """Stamp each archer with the Khelo India code their rows printed.

        Applied once at the end rather than per row: an archer appears in many
        rows and the code is the same on all of them. Kept even when the archer
        also has a real AAI id, because it is the join key for any future Khelo
        India document - those print no AAI number at all.
        """
        if not self._kids:
            return
        with self._conn.cursor() as cur:
            cur.executemany(
                "update athletes set kid = %s where athlete_id = %s and kid is distinct from %s",
                [(kid, athlete_id, kid) for athlete_id, kid in self._kids.items()],
            )
        self._report.record(
            "khelo india codes", read=len(self._kids), loaded=len(self._kids)
        )

    def run(self) -> LoadReport:
        """Load everything, in dependency order."""
        self._begin_run("master workbooks")
        self._prime_caches()
        try:
            self.load_profiles()
            self.load_competitions()
            self.load_qualification()
            self.load_eliminations()
            self.load_round_robin()
            self.load_trial_standings()
            self.load_benchmarks()
            self._apply_kids()
            self._record_issues()
            self._finish_run(True, f"{len(self._report.issues)} issue(s) recorded")
        except Exception as exc:  # noqa: BLE001
            self._finish_run(False, f"{type(exc).__name__}: {exc}")
            raise
        return self._report
