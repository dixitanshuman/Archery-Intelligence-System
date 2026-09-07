"""Merging the national and international qualification datasets.

Both datasets were standardised in the earlier phases, so merging is a matter of
identity rather than translation: the same athlete at the same competition must
end up as one score, and the same competition seen from both datasets must end
up as one column.

Two rules do the work.

*Rounds are averaged.* A multi-round selection trial publishes two or three
qualification rounds per athlete, each as its own row. They are all
qualification scores over the same distance, so an athlete's score for that
competition is their mean. Single-round competitions are unaffected.

*Implausibly low scores are dropped.* The national data contains a handful of
scores in the single and double digits out of 720 - retirements and abandoned
rounds rather than performances. Left in, one of them halves an athlete's
Average Score while leaving Potential untouched. They are excluded above a
documented threshold and every exclusion is reported, so nothing disappears
silently.

Two data problems are found here and handled differently.

*Exactly repeated rows are collapsed.* A few source documents were extracted
into the master twice, producing byte-identical rows down to the record index.
Averaging a duplicated round changes no mean, but the duplicates are removed
anyway so round counts mean what they say.

*Ids shared by two athletes are reported, not resolved.* A small number of AAI
ids carry results for two different archers, which would otherwise average two
people into one history. Splitting them automatically is unsafe - most differing
spellings under one id are the same person, and the few genuine collisions are
hard to tell from a misspelling ("nidhi" / "nadhi"). So the default is to keep
every score and report the conflict, leaving the fix where it belongs, in the
source data. ``split_conflicts=True`` excludes the non-dominant athlete's rows
for callers who would rather lose a little data than blend two archers.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from analysis.identity import same_person
from analysis.records import (
    AthleteScore,
    Competition,
    CompetitionKey,
    normalise_name,
    parse_competition_date,
)
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["MergeResult", "DroppedScore", "merge_qualifications", "MIN_PLAUSIBLE_SCORE"]

#: Scores below this are treated as retirements, not performances. A full
#: 72-arrow round scored this low is not a result anyone would benchmark: it
#: means the athlete stopped shooting. Configurable on the CLI.
MIN_PLAUSIBLE_SCORE = 400.0

#: Rows the international scraper writes to record a competition with no Indian
#: entrants. They carry no athlete and must never become a column.
_MARKER_RECORD_TYPES = {"(no indian athletes)"}

_VALID_LEVELS = {"Senior", "Junior", "Sub Junior"}
_VALID_EVENTS = {"Recurve", "Compound"}
_VALID_DISTANCES = {"70m", "60m", "50m"}


@dataclass(frozen=True, slots=True)
class DroppedScore:
    """One row excluded from the analysis, with the reason."""

    aai_id: str
    name: str
    competition: str
    day: str
    score: Any
    reason: str

    def as_row(self) -> dict[str, Any]:
        return {
            "AAI ID": self.aai_id,
            "Player Name": self.name,
            "Competition": self.competition,
            "Date": self.day,
            "Score": self.score,
            "Reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class IdConflict:
    """One AAI id that carries results for more than one athlete."""

    aai_id: str
    kept_name: str
    kept_rows: int
    other_name: str
    other_rows: int
    resolved: bool

    def as_row(self) -> dict[str, Any]:
        return {
            "AAI ID": self.aai_id,
            "Dominant Name": self.kept_name,
            "Rows": self.kept_rows,
            "Other Name": self.other_name,
            "Other Rows": self.other_rows,
            "Handling": "other athlete's rows excluded" if self.resolved else "kept, needs review",
        }


@dataclass(slots=True)
class MergeResult:
    """The merged competition history."""

    scores: list[AthleteScore] = field(default_factory=list)
    competitions: dict[CompetitionKey, Competition] = field(default_factory=dict)
    dropped: list[DroppedScore] = field(default_factory=list)
    #: Competitions seen in both datasets, kept once. Reported, not an error.
    shared_competitions: list[str] = field(default_factory=list)
    #: Ids naming more than one athlete. Reported whether or not they were split.
    id_conflicts: list[IdConflict] = field(default_factory=list)
    duplicate_rows_removed: int = 0

    def competitions_newest_first(self) -> list[Competition]:
        return sorted(self.competitions.values(), key=lambda c: c.key, reverse=True)


def _clean(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in {"none", "nan"} else text


def _rank(value: Any) -> int | None:
    """The printed placing, or ``None`` where the page printed none.

    Blank is the ordinary case below a bracket cut and means "not printed",
    never "placed nowhere". Anything that is not a plausible position is read as
    a misread column rather than believed.
    """
    text = _clean(value)
    if not text:
        return None
    try:
        rank = int(float(text))
    except (TypeError, ValueError):
        return None
    return rank if 1 <= rank <= 500 else None


def _numeric(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # reject NaN


def _usable_rows(rows: Iterable[dict], source: str, dropped: list[DroppedScore]) -> list[dict]:
    """Rows that describe a real individual qualification result."""
    kept: list[dict] = []
    for row in rows:
        record_type = _clean(row.get("record_type")).lower()
        if record_type in _MARKER_RECORD_TYPES:
            continue  # a placeholder, not a result - never becomes a column

        aai_id = _clean(row.get("AAI_ID"))
        name = _clean(row.get("Name"))
        day = parse_competition_date(row.get("Comp_Date"))
        total = _numeric(row.get("Total"))
        level = _clean(row.get("Event Level"))
        event = _clean(row.get("Event Name"))
        distance = _clean(row.get("Event Distance"))

        problem = None
        if not aai_id:
            problem = "no AAI id"
        elif day is None:
            problem = f"unreadable competition date {row.get('Comp_Date')!r}"
        elif total is None:
            problem = "no total score"
        elif level not in _VALID_LEVELS:
            problem = f"unknown event level {level!r}"
        elif event not in _VALID_EVENTS:
            problem = f"event out of scope ({event!r})"
        elif distance not in _VALID_DISTANCES:
            problem = f"unknown distance {distance!r}"

        if problem:
            dropped.append(
                DroppedScore(
                    aai_id,
                    name,
                    _clean(row.get("Comp_Name")),
                    _clean(row.get("Comp_Date")),
                    row.get("Total"),
                    f"{source}: {problem}",
                )
            )
            continue

        kept.append(row)
    return kept


def _deduplicate(rows: list[dict]) -> tuple[list[dict], int]:
    """Drop byte-identical result rows, keeping the first of each."""
    seen: set[tuple] = set()
    kept: list[dict] = []
    for row in rows:
        signature = (
            _clean(row.get("AAI_ID")),
            normalise_name(row.get("Comp_Name")),
            _clean(row.get("Comp_Date")),
            _clean(row.get("Event Level")),
            _clean(row.get("Event Distance")),
            _clean(row.get("Round")),
            normalise_name(row.get("Name")),
            _clean(row.get("Total")),
        )
        if signature in seen:
            continue
        seen.add(signature)
        kept.append(row)
    return kept, len(rows) - len(kept)


def _find_id_conflicts(
    rows: Sequence[dict],
    split: bool,
    aliases: frozenset[tuple[str, str]] = frozenset(),
) -> tuple[dict[str, str], list[IdConflict]]:
    """Ids naming more than one athlete, and the name to keep for each.

    The kept name is the one on the most rows. Returns an empty mapping when
    *split* is false, so the caller keeps every score.

    *aliases* holds ``(id, name)`` pairs already confirmed as the same athlete.
    Some archers appear under names no automatic test could reconcile - AAI-9750
    is both "Ashok Limba" and "Ashok Kumar" - so once a human has confirmed one,
    it stops being reported and the report stays a list of real problems.
    """
    per_id: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        per_id[_clean(row.get("AAI_ID"))][normalise_name(row.get("Name"))] += 1

    keep: dict[str, str] = {}
    conflicts: list[IdConflict] = []
    for aai_id, names in per_id.items():
        if len(names) < 2:
            continue
        dominant, dominant_rows = names.most_common(1)[0]
        for name, count in names.items():
            if name == dominant or same_person(dominant, name):
                continue
            if (aai_id, name) in aliases:
                continue  # confirmed as the same athlete
            conflicts.append(
                IdConflict(aai_id, dominant, dominant_rows, name, count, resolved=split)
            )
            if split:
                keep[aai_id] = dominant

    if conflicts:
        logger.warning(
            "%d AAI id(s) carry results for more than one athlete%s",
            len({c.aai_id for c in conflicts}),
            "; non-dominant rows excluded" if split else "; kept for review",
        )
    return keep, conflicts


def _drop_non_person_names(
    rows: list[dict], excluded: frozenset[str], source: str, dropped: list[DroppedScore]
) -> list[dict]:
    """Remove rows whose athlete name is not a person.

    A few documents put a state or club heading where the name belongs, so the
    row carries a real score under a name like ``haryana`` or ``rspb``. The score
    then gets credited to whichever id the row happens to hold, which may be an
    athlete who never shot that competition. It cannot be attributed to anyone
    with confidence, so it is excluded and listed.
    """
    if not excluded:
        return rows
    kept: list[dict] = []
    for row in rows:
        if normalise_name(row.get("Name")) in excluded:
            dropped.append(
                DroppedScore(
                    _clean(row.get("AAI_ID")),
                    _clean(row.get("Name")),
                    _clean(row.get("Comp_Name")),
                    _clean(row.get("Comp_Date")),
                    row.get("Total"),
                    f"{source}: name is not a person, cannot be attributed",
                )
            )
            continue
        kept.append(row)
    return kept


def merge_qualifications(
    national: Sequence[dict],
    international: Sequence[dict],
    *,
    min_score: float = MIN_PLAUSIBLE_SCORE,
    split_conflicts: bool = False,
    excluded_names: frozenset[str] = frozenset(),
    confirmed_aliases: frozenset[tuple[str, str]] = frozenset(),
) -> MergeResult:
    """Combine both datasets into one score per athlete per competition."""
    result = MergeResult()

    rows = _usable_rows(national, "National", result.dropped)
    rows_intl = _usable_rows(international, "International", result.dropped)

    rows = _drop_non_person_names(rows, excluded_names, "National", result.dropped)
    rows_intl = _drop_non_person_names(
        rows_intl, excluded_names, "International", result.dropped
    )

    rows, removed_national = _deduplicate(rows)
    rows_intl, removed_intl = _deduplicate(rows_intl)
    result.duplicate_rows_removed = removed_national + removed_intl
    if result.duplicate_rows_removed:
        logger.info("Removed %d exactly repeated row(s)", result.duplicate_rows_removed)

    keep_name, result.id_conflicts = _find_id_conflicts(
        rows + rows_intl, split_conflicts, confirmed_aliases
    )
    if keep_name:
        for batch in (rows, rows_intl):
            for row in list(batch):
                aai_id = _clean(row.get("AAI_ID"))
                wanted = keep_name.get(aai_id)
                if wanted is not None and normalise_name(row.get("Name")) != wanted:
                    batch.remove(row)
                    result.dropped.append(
                        DroppedScore(
                            aai_id,
                            _clean(row.get("Name")),
                            _clean(row.get("Comp_Name")),
                            _clean(row.get("Comp_Date")),
                            row.get("Total"),
                            f"AAI id also used by {wanted!r}; excluded to avoid "
                            "averaging two athletes",
                        )
                    )

    # (athlete, competition, distance) -> the round totals published for it.
    grouped: dict[tuple, list[float]] = defaultdict(list)
    # The same key -> the rank printed beside each of those rounds.
    ranks: dict[tuple, list[int | None]] = defaultdict(list)
    meta: dict[tuple, dict] = {}
    origin: dict[CompetitionKey, set[str]] = defaultdict(set)

    for source, batch in (("National", rows), ("International", rows_intl)):
        for row in batch:
            day = parse_competition_date(row["Comp_Date"])
            display = _clean(row.get("Comp_Name"))
            level = _clean(row.get("Event Level"))
            key = CompetitionKey(normalise_name(display), day, level)

            if key not in result.competitions:
                result.competitions[key] = Competition(key, display, source)
            origin[key].add(source)

            group = (_clean(row.get("AAI_ID")), key, _clean(row.get("Event Distance")))
            grouped[group].append(float(row["Total"]))
            ranks[group].append(_rank(row.get("Rank")))
            meta.setdefault(group, row)

    result.shared_competitions = [
        result.competitions[key].header for key, sources in origin.items() if len(sources) > 1
    ]
    if result.shared_competitions:
        logger.info(
            "%d competition(s) appear in both datasets and were kept once",
            len(result.shared_competitions),
        )

    for group, totals in grouped.items():
        aai_id, key, distance = group
        row = meta[group]
        score = sum(totals) / len(totals)

        if score < min_score:
            result.dropped.append(
                DroppedScore(
                    aai_id,
                    _clean(row.get("Name")),
                    _clean(row.get("Comp_Name")),
                    _clean(row.get("Comp_Date")),
                    round(score, 1),
                    f"below the {min_score:g} plausibility threshold "
                    f"({len(totals)} round(s) averaged)",
                )
            )
            continue

        result.scores.append(
            AthleteScore(
                aai_id=aai_id,
                name=_clean(row.get("Name")),
                gender=_clean(row.get("Gender")),
                distance=distance,
                event=_clean(row.get("Event Name")),
                level=key.level,
                competition=key,
                score=score,
                rounds=len(totals),
                # Only a single-round entry carries its printed rank forward.
                # Where two or three rounds were averaged the score is a mean of
                # as many separate standings, and each round's printed rank
                # belongs to that round rather than to the mean.
                printed_rank=(ranks[group][0] if len(totals) == 1 else None),
            )
        )

    # A competition every one of whose scores was dropped would otherwise stay
    # as an all-zero column. Drop those columns too.
    live = {score.competition for score in result.scores}
    for key in [k for k in result.competitions if k not in live]:
        del result.competitions[key]

    logger.info(
        "Merged %d athlete-competition scores across %d competitions (%d rows dropped)",
        len(result.scores),
        len(result.competitions),
        len(result.dropped),
    )
    return result
