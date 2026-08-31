"""Scrape Indian qualification results from World Archery competitions.

Writes to its own workbook, ``Master_Results_International.xlsx``, using the
same columns as the domestic extraction so the two can be merged later. The
domestic master is never touched.

The workbook is also the resume record: every row carries the competition id it
came from, so a competition already present is skipped outright. An interrupted
run therefore picks up where it stopped without re-fetching anything.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

from openpyxl import load_workbook

from config import Settings
from extractors.archery.extractor import COLUMNS
from processors.excel_writer import MasterExcelWriter
from scrapers.worldarchery.api import Competition, WorldArcheryApi
from scrapers.worldarchery.categories import categorise
from utils.logger import get_logger, log_event
from utils.paths import long_path, path_exists

logger = get_logger(__name__)

__all__ = ["InternationalScraper", "ScrapeSummary"]

#: Only these athletes are wanted.
TARGET_NOC = "IND"

#: Every row records which competition it came from, which is what makes the
#: workbook itself the resume record.
COMPETITION_ID_COLUMN = "wa_competition_id"

#: Qualification results are round 1 by definition; eliminations are ignored.
QUALIFICATION_ROUND = 1


@dataclass(slots=True)
class ScrapeSummary:
    """What a run did."""

    competitions_seen: int = 0
    competitions_scraped: int = 0
    competitions_skipped: int = 0
    rows: int = 0
    athletes: int = 0
    without_halves: int = 0
    failures: list[tuple[str, str]] = field(default_factory=list)
    duration_seconds: float = 0.0


class InternationalScraper:
    """Collects Indian qualification rows from World Archery."""

    def __init__(
        self,
        settings: Settings,
        *,
        api: WorldArcheryApi | None = None,
        master_path: Path | None = None,
    ) -> None:
        self._settings = settings
        self._api = api or WorldArcheryApi()
        self._master = master_path or (
            settings.paths.master_excel_path.with_name("Master_Results_International.xlsx")
        )
        self._writer = MasterExcelWriter(settings.excel, self._master)

    @property
    def master_path(self) -> Path:
        return self._master

    # -- resume ------------------------------------------------------------

    def already_scraped(self) -> set[int]:
        """Competition ids already present in the international workbook."""
        if not path_exists(self._master):
            return set()

        try:
            workbook = load_workbook(long_path(self._master), read_only=True)
            sheet = workbook[self._settings.excel.master_sheet_name]
            rows = sheet.iter_rows(values_only=True)
            header = [str(h or "") for h in next(rows)]
            if COMPETITION_ID_COLUMN not in header:
                return set()
            at = header.index(COMPETITION_ID_COLUMN)
            done = {int(r[at]) for r in rows if r[at] not in (None, "")}
            workbook.close()
            return done
        except Exception as exc:  # pragma: no cover - a broken file must not stop a run
            logger.warning("Could not read %s for resume: %s", self._master.name, exc)
            return set()

    # -- run ---------------------------------------------------------------

    def run(self, *, years: int = 2, limit: int | None = None) -> ScrapeSummary:
        """Scrape every eligible competition in the window."""
        summary = ScrapeSummary()
        started = time.monotonic()

        until = date.today()
        since = until - timedelta(days=round(365.25 * years))
        done = self.already_scraped()

        print(f"\nWindow: {since} to {until}")
        print(f"Already in {self._master.name}: {len(done)} competitions\n")

        competitions = list(self._api.competitions(since=since, until=until))
        total = len(competitions)
        print(f"{total} outdoor target competitions with results in window\n")

        for index, competition in enumerate(competitions, start=1):
            summary.competitions_seen += 1
            label = f"Competition {index} of {total}"

            if competition.id in done:
                summary.competitions_skipped += 1
                print(f"{label}: {competition.name[:52]} - already scraped, skipped")
                continue

            print(f"{label}: {competition.name[:52]}  ({competition.start})")
            try:
                rows = self._scrape_competition(competition, summary)
            except Exception as exc:  # noqa: BLE001 - one failure must not stop the run
                summary.failures.append((competition.name, str(exc)))
                logger.exception("Failed on competition %s", competition.id)
                print(f"   ERROR: {exc}")
                continue

            if rows:
                self._writer.append(rows)
                summary.rows += len(rows)
                summary.competitions_scraped += 1
                print(f"   Status: Completed - {len(rows)} rows written")
            else:
                # Recorded as scraped even with no Indians, so it is not
                # revisited on the next run.
                self._writer.append([self._empty_marker(competition)])
                summary.competitions_scraped += 1
                print("   Status: Completed - no Indian athletes")

            if limit and summary.competitions_scraped >= limit:
                print(f"\nStopping after {limit} competitions as requested.")
                break

        summary.duration_seconds = time.monotonic() - started
        return summary

    # -- one competition ---------------------------------------------------

    def _scrape_competition(
        self, competition: Competition, summary: ScrapeSummary
    ) -> list[dict[str, Any]]:
        """Every Indian qualification row for one competition."""
        rows: list[dict[str, Any]] = []

        for code in competition.categories:
            category = categorise(code)
            if category is None:
                continue  # Barebow, para, masters, team - out of scope

            try:
                standings = self._api.qualification(competition.id, code)
            except Exception as exc:
                summary.failures.append((f"{competition.name} / {code}", str(exc)))
                logger.warning("Category %s failed: %s", code, exc)
                continue

            indians = [
                r
                for r in standings
                if str(r.get("Athlete", {}).get("NOC", "")).strip().upper() == TARGET_NOC
            ]
            if not indians:
                continue

            extracted = 0
            for entry in indians:
                row = self._build_row(competition, category, entry, summary)
                if row is not None:
                    rows.append(row)
                    extracted += 1

            summary.athletes += extracted
            print(
                f"   Event: {category.event_level} {category.event_name} "
                f"{category.gender}  |  Indian athletes: {len(indians)}  |  "
                f"Rows extracted: {extracted}"
            )

        return rows

    def _build_row(
        self,
        competition: Competition,
        category: Any,
        entry: dict,
        summary: ScrapeSummary,
    ) -> dict[str, Any] | None:
        """Turn one standings entry into an output row."""
        athlete = entry.get("Athlete") or {}
        athlete_id = str(athlete.get("Id") or "").strip()
        total = _as_int(entry.get("Score"))

        if not total:
            # A zero total is a withdrawal or a no-show, not a result.
            logger.debug("Skipping %s with no score", athlete_id)
            return None

        score_1 = score_2 = None
        try:
            halves = self._api.halves(competition.id, category.code, athlete_id)
        except Exception as exc:
            logger.warning("Arrows unavailable for %s: %s", athlete_id, exc)
            halves = []

        if len(halves) == 2 and sum(halves) == total:
            score_1, score_2 = halves
        elif len(halves) == 2:
            # Published halves that disagree with the published total: trust the
            # halves and compute, but say so.
            score_1, score_2 = halves
            logger.warning(
                "Halves %s do not sum to the published total %s for %s in %s",
                halves,
                total,
                athlete_id,
                competition.name,
            )
        else:
            # Only a combined total was published. The rule is never to invent
            # a split, so the halves stay empty and the total stands.
            summary.without_halves += 1
            logger.info(
                "Split scores unavailable for %s in %s (%s)",
                athlete_id,
                competition.name,
                category.code,
                extra={"event": "wa.halves_unavailable"},
            )

        computed = (score_1 + score_2) if score_1 is not None else total

        return {
            COMPETITION_ID_COLUMN: competition.id,
            "source_file": f"WorldArchery/{competition.id}",
            "record_type": "Results",
            "Comp_Name": competition.name,
            "Comp_Date": competition.comp_date,
            "Venue": competition.venue,
            "AAI_ID": athlete_id,  # World Archery player id; mapped to AAI later
            "Name": _athlete_name(athlete),
            "Gender": category.gender,
            "Event Distance": category.event_distance,
            "Event Level": category.event_level,
            "Event Name": category.event_name,
            "Round": QUALIFICATION_ROUND,
            "Score 1": score_1,
            "Score 2": score_2,
            "Total": computed,
        }

    @staticmethod
    def _empty_marker(competition: Competition) -> dict[str, Any]:
        """A single row recording that a competition held no Indian athletes.

        Without it the competition would be re-fetched on every future run.
        """
        return {
            COMPETITION_ID_COLUMN: competition.id,
            "source_file": f"WorldArchery/{competition.id}",
            "record_type": "(no Indian athletes)",
            "Comp_Name": competition.name,
            "Comp_Date": competition.comp_date,
            "Venue": competition.venue,
        }


def _as_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number or None


def _athlete_name(athlete: dict) -> str:
    """Readable name from the API's given/family name fields.

    The feed carries stray spacing and the occasional duplicated name
    ("Simranjot singh Simranjot singh"), so parts are trimmed and repeats
    collapsed.
    """
    given = str(athlete.get("GName") or "").strip()
    family = str(athlete.get("FName") or "").strip()
    parts = [p for p in (given, family) if p and p != "."]

    if len(parts) == 2 and parts[0].casefold() == parts[1].casefold():
        parts = parts[:1]
    return " ".join(" ".join(parts).split())
