"""Where an AAI id comes from, when the bracket does not print one.

A bracket prints a name and a unit and no identifier, and an id is looked for in
three places in order of how much they narrow the field:

1. **The qualification table of the same document.** Every archer in a bracket
   qualified for it, so they are in that table with their id - a field of a few
   hundred names, all of whom demonstrably shot here.
2. **Any other table in the same document.** :func:`read_document_ids` scans
   every page for an id printed beside a name, which picks up entry lists,
   participation tables and the sections the qualification extractor skips as
   out of scope. A document that prints no qualification table almost always
   prints a list of its archers somewhere.
3. **The national roster** in ``Results/player_profile_master.xlsx`` - twelve
   and a half thousand archers, and the last resort.

The document is preferred over the roster at every step, because a name that
appears twice nationally usually appears once in one competition. Two rules
keep the roster honest when it is reached:

**The search is narrowed by bow style and gender before any name is compared.**
The roster records both, and a bracket knows both from its category heading, so
a compound women's bracket is matched against compound women only. That removes
most of the collisions rather than resolving them afterwards.

**A name that matches more than one archer gets no id.** Twelve thousand names
contain repeats - the qualification data alone has two archers called Harsh
Kumar - and the roster carries no score to tell them apart. The match is left
without an id and the ambiguity is reported, which is the same rule the
document-level lookup follows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from openpyxl import load_workbook

from extractors.archery.layout import AAI_PATTERN, Cell, aai_id_or_blank, group_lines
from extractors.loaders.base import LoadedDocument
from utils.logger import get_logger
from utils.paths import long_path, path_exists

logger = get_logger(__name__)

__all__ = [
    "ProfileRoster",
    "load_profile_roster",
    "read_document_ids",
    "roster_key",
]

#: Columns read from the profile workbook. Others are ignored, so a roster
#: that gains a column needs no change here.
_ID_COLUMN = "aai_member_id"
_NAME_COLUMN = "player_name"
_GENDER_COLUMN = "gender"
_CATEGORY_COLUMN = "playing_category"

#: The key a roster is grouped under: bow style and gender, both as the event
#: headings write them.
_MEN, _WOMEN = "Men", "Women"


def roster_key(event_name: str, gender: str) -> tuple[str, str]:
    """The group a category belongs to: ``("Recurve", "Women")``."""
    bow = str(event_name or "").strip().title()
    female = str(gender or "").strip().casefold().startswith(("f", "w", "g"))
    return bow, _WOMEN if female else _MEN


@dataclass(slots=True)
class ProfileRoster:
    """Archers by bow style and gender, for the id fallback."""

    groups: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    #: How many archers were read, for the log.
    size: int = 0

    def for_category(self, event_name: str, gender: str) -> dict[str, str]:
        """Every archer of one bow style and gender, as ``{aai_id: name}``."""
        return self.groups.get(roster_key(event_name, gender), {})

    def for_gender(self, gender: str) -> dict[str, str]:
        """Every archer of one gender, whatever bow style the roster records.

        The roster keeps one bow style per archer and it is not always the one
        they shot in a given competition - archers shoot both, and a profile
        can be years out of date. This is the wider net, used only when the
        narrow one comes back empty.
        """
        wanted = roster_key("", gender)[1]
        found: dict[str, str] = {}
        for (_, group_gender), archers in self.groups.items():
            if group_gender == wanted:
                found.update(archers)
        return found

    @property
    def is_empty(self) -> bool:
        return not self.groups

    def gender_by_id(self) -> dict[str, str]:
        """``{aai_id: gender}`` for every archer the roster knows.

        Built from the same groups the id fallback uses, so there is one read of
        the workbook per run however many things ask. Used to check a heading
        against the archers who are actually in its table: one document heads
        its sub-junior girls' page "Boys", and the archers under it are the only
        evidence that says so.
        """
        out: dict[str, str] = {}
        for (_, gender), archers in self.groups.items():
            for aai_id in archers:
                out[aai_id] = gender
        return out


def load_profile_roster(path: Path) -> ProfileRoster:
    """Read the profile workbook, or return an empty roster.

    A missing or unreadable roster is not a failure: the ids from the
    document's own qualification rows still stand, and the matches are recorded
    by name either way. It is logged so the omission is visible.
    """
    roster = ProfileRoster()
    if not path_exists(path):
        logger.debug("No athlete roster at %s; ids will come from the document alone", path)
        return roster

    try:
        workbook = load_workbook(long_path(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - never block extraction on this
        logger.warning("Could not read the athlete roster %s: %s", path.name, exc)
        return roster

    try:
        sheet = workbook[workbook.sheetnames[0]]
        rows = sheet.iter_rows(values_only=True)
        header = [str(value or "").strip() for value in next(rows, ())]
        if _ID_COLUMN not in header or _NAME_COLUMN not in header:
            logger.warning(
                "%s has no %r/%r columns; ignoring it", path.name, _ID_COLUMN, _NAME_COLUMN
            )
            return roster

        index = {name: position for position, name in enumerate(header)}
        for row in rows:
            aai_id = _cell(row, index.get(_ID_COLUMN))
            name = _cell(row, index.get(_NAME_COLUMN))
            if not aai_id or not name:
                continue
            key = roster_key(
                _cell(row, index.get(_CATEGORY_COLUMN)),
                _cell(row, index.get(_GENDER_COLUMN)),
            )
            roster.groups.setdefault(key, {})[aai_id] = name
            roster.size += 1
    finally:
        workbook.close()

    logger.info(
        "Athlete roster: %d archer(s) in %d bow/gender group(s) from %s",
        roster.size,
        len(roster.groups),
        path.name,
        extra={"event": "elimination.roster_loaded"},
    )
    return roster


def _cell(row: tuple, position: int | None) -> str:
    if position is None or position >= len(row):
        return ""
    value = row[position]
    return "" if value is None else " ".join(str(value).split())


# ---------------------------------------------------------------------------
# The document's own directory of identifiers
# ---------------------------------------------------------------------------

#: A name needs this many letters before it is worth indexing. Two guards
#: against a stray initial being taken for an archer.
_MIN_NAME_LETTERS: Final[int] = 3


def read_document_ids(document: LoadedDocument) -> dict[str, str]:
    """Every AAI id printed anywhere in *document*, with the name beside it.

    This is deliberately independent of what the qualification extractor kept.
    It reads *every* page and every table, so it also picks up the entry list, a
    participation summary, and the sections extraction skips as out of scope -
    an Indian Round table lists the same archers as the recurve one, and their
    ids are just as good.

    The name is taken from the same cell as the id when the two are printed
    hard against each other (``AAI-010554Riya tewatia``, which is how these
    tables render), and otherwise from the next block of letters on the line -
    which is the column order every one of these documents uses.
    """
    found: dict[str, str] = {}
    for page in document.iter_pages():
        words = document.words(page.number)
        if not words:
            continue
        for line in group_lines(words):
            cells = list(line.cells())
            for position, cell in enumerate(cells):
                aai_id = aai_id_or_blank(cell.text)
                if not aai_id or aai_id in found:
                    continue
                name = _name_beside(cell, cells[position + 1 :])
                if name:
                    found[aai_id] = name
    return found


def _name_beside(cell: Cell, following: list[Cell]) -> str:
    """The archer's name for an id, from its own cell or the next one."""
    remainder = AAI_PATTERN.sub("", cell.text, count=1).strip(" .-:")
    if _reads_as_name(remainder):
        return " ".join(remainder.split())
    for candidate in following:
        text = candidate.text.strip()
        if _reads_as_name(text):
            return " ".join(text.split())
        # A number between the id and the name is a serial or a target; keep
        # looking. Anything else means the row is not shaped as expected.
        if not text.replace(".", "").isdigit():
            break
    return ""


def _reads_as_name(text: str) -> bool:
    letters = sum(1 for char in text if char.isalpha())
    return letters >= _MIN_NAME_LETTERS and not text.strip().isdigit()
