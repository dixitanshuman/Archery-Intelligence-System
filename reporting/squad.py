"""Who is a VBF athlete, and what to do when that is not obvious.

``Player_Profile_VBF.xlsx`` is the single source of truth. No squad name appears
anywhere in this package's code: change the workbook and the reports change.

Finding the squad in a competition runs in that file's own terms, id first::

    AAI id present in the competition   -> matched, no ambiguity possible
    otherwise, search the entry names   -> exact, then all-parts, then fuzzy
    still not exactly one candidate     -> ask, and never guess

The id path carries almost everything, because both the roster and the extracted
rows are keyed on the AAI id. The name path exists for the case that id matching
cannot cover: an athlete whose id was misprinted in the source document, or read
wrongly off a low-quality scan. That case is real - ``id_corrections.csv`` exists
because of it - and dropping those athletes silently would mean a squad member
shooting a competition and simply not appearing in the report on it.

Name searching reuses :func:`analysis.identity.search_roster`, which already
encodes what this project has learned about these names: it handles reordering
("Mahek Pathan" finding "PATHAN MAHEK JAKIRKHAN"), dropped middle names and small
misspellings, while refusing to expand initials or lean on whole-string
similarity because both collide different archers at roster scale. The search
here runs over one competition's entry list rather than a 12,513-name roster,
which makes it safer, not less safe.

Ambiguity is put to the operator on the terminal, and the answer is stored
against the document's content hash in the framework's existing clarification
store - so a question is asked once, and regenerating the same report later runs
unattended. Declining to answer excludes that athlete and says so in the report;
it never picks one of the candidates.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Sequence

from analysis.identity import search_roster
from analysis.profiles import PlayerProfile
from analysis.records import AthleteScore
from core.models import ClarificationRequest
from processors.clarification import ClarificationService
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "SquadMember",
    "SquadRoster",
    "SquadMatch",
    "MatchOutcome",
    "load_squad",
    "find_squad_entries",
]

#: The field name the clarification store keys athlete questions under.
_MATCH_FIELD = "vbf_athlete_identity"


def _clean(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in {"none", "nan"} else text


@dataclass(frozen=True, slots=True)
class SquadMember:
    """One VBF athlete, exactly as the squad workbook describes them."""

    profile: PlayerProfile
    #: Every column of the squad workbook, so a future column reaches the report
    #: without a change here.
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def aai_id(self) -> str:
        return self.profile.aai_id

    @property
    def name(self) -> str:
        return self.profile.name

    def age_on(self, day: date) -> int | None:
        return self.profile.age_on(day)


@dataclass(slots=True)
class SquadRoster:
    """The VBF squad, indexed by AAI id."""

    members: list[SquadMember] = field(default_factory=list)
    # Declared rather than assigned in __post_init__: a slots dataclass has no
    # __dict__, so an undeclared attribute cannot be set at all.
    _by_id: dict[str, SquadMember] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._by_id = {m.aai_id: m for m in self.members}

    def __len__(self) -> int:
        return len(self.members)

    def get(self, aai_id: str) -> SquadMember | None:
        return self._by_id.get(_clean(aai_id))

    @property
    def ids(self) -> frozenset[str]:
        return frozenset(self._by_id)


class MatchOutcome:
    """How a squad member was located in the competition."""

    BY_ID = "matched on AAI id"
    BY_NAME = "matched on name"
    ANSWERED = "identified by the operator"
    ABSENT = "did not compete"
    AMBIGUOUS = "ambiguous - excluded pending an answer"


@dataclass(slots=True)
class SquadMatch:
    """One squad member's presence, or absence, at the competition."""

    member: SquadMember
    outcome: str
    #: The competition scores attributed to them. Empty when absent.
    scores: list[AthleteScore] = field(default_factory=list)
    #: Candidate entries when the match was ambiguous, for the report.
    candidates: tuple[str, ...] = ()
    detail: str = ""

    @property
    def competed(self) -> bool:
        return bool(self.scores)


def load_squad(rows: Iterable[dict]) -> SquadRoster:
    """Read ``Player_Profile_VBF.xlsx`` rows into the roster.

    The squad workbook is written by ``build_vbf_profile.py`` with the profile
    master's exact columns, so :class:`analysis.profiles.ProfileIndex` already
    knows how to read it - including the several date-of-birth formats the roster
    mixes. Reusing it keeps one parser for one file format.

    Rows without an AAI id are skipped and logged: the id is the roster's primary
    key, and an entry without one cannot be matched to a result.
    """
    from analysis.profiles import ProfileIndex

    materialised = [dict(row) for row in rows]
    index = ProfileIndex(materialised)

    members: list[SquadMember] = []
    skipped = 0
    for row in materialised:
        aai_id = _clean(row.get("aai_member_id"))
        profile = index.lookup(aai_id, "") if aai_id else None
        if profile is None:
            skipped += 1
            continue
        members.append(SquadMember(profile=profile, raw=row))

    if skipped:
        logger.warning("%d squad row(s) have no usable aai_member_id; skipped", skipped)
    logger.info("VBF squad: %d athlete(s)", len(members))
    return SquadRoster(members)


def find_squad_entries(
    roster: SquadRoster,
    competition_scores: Sequence[AthleteScore],
    *,
    clarifications: ClarificationService,
    source_file: str,
    source_sha256: str,
) -> list[SquadMatch]:
    """Locate every squad member in one competition's merged scores.

    Returns one :class:`SquadMatch` per squad member, competed or not, so the
    report can state who was expected and did not appear as well as who did.
    """
    by_id: dict[str, list[AthleteScore]] = defaultdict(list)
    for score in competition_scores:
        by_id[score.aai_id].append(score)

    # Entry list for the name search: one display name per competing id.
    entry_names = {
        aai_id: _most_common(s.name for s in scores) for aai_id, scores in by_id.items()
    }

    matches: list[SquadMatch] = []
    for member in roster.members:
        matches.append(
            _match_one(
                member,
                by_id,
                entry_names,
                clarifications=clarifications,
                source_file=source_file,
                source_sha256=source_sha256,
            )
        )

    competed = sum(1 for m in matches if m.competed)
    logger.info(
        "%d of %d squad athlete(s) competed at %s",
        competed,
        len(roster),
        source_file,
        extra={"event": "report.squad_matched", "competed": competed},
    )
    return matches


def _match_one(
    member: SquadMember,
    by_id: dict[str, list[AthleteScore]],
    entry_names: dict[str, str],
    *,
    clarifications: ClarificationService,
    source_file: str,
    source_sha256: str,
) -> SquadMatch:
    """Find one squad member, asking whenever the identifiers disagree.

    The AAI id is the authoritative key: both the squad roster and the extracted
    results are keyed on it. When it matches, the athlete is found and no
    ambiguity is possible.

    When it does not match, a name resemblance is **not** treated as evidence of
    identity, however close it looks. A real case makes the reason concrete: the
    squad holds "SAHIL" (AAI-1387), and this competition contains "Sahil Rajesh
    jadhav" carrying a different id entirely. Accepting that on the strength of a
    shared first name put another archer's scores, ranking and history into
    Sahil's report - a squad member who did not shoot the competition at all.

    So a name hit against a different id raises a question instead. The two
    possibilities it distinguishes are both real: the source document misprinted
    an id (which is why ``id_corrections.csv`` exists), or the names simply
    collide. Only a human can tell them apart, and the cost of guessing wrong is
    a fabricated result in a selection document.
    """
    if direct := by_id.get(member.aai_id):
        return SquadMatch(member, MatchOutcome.BY_ID, list(direct))

    # No id match. Most squad members simply did not enter, so only search names
    # when there is a name to search with.
    if not member.name:
        return SquadMatch(member, MatchOutcome.ABSENT)

    tier, hits = search_roster(member.name, entry_names)
    if not hits:
        return SquadMatch(member, MatchOutcome.ABSENT)

    # A hit means one or more entries resemble the name while carrying a
    # different id. That disagreement is exactly what a human has to settle.
    return _ask(
        member,
        hits,
        by_id,
        entry_names,
        tier=tier,
        clarifications=clarifications,
        source_file=source_file,
        source_sha256=source_sha256,
    )


def _ask(
    member: SquadMember,
    hits: Sequence[str],
    by_id: dict[str, list[AthleteScore]],
    entry_names: dict[str, str],
    *,
    tier: str,
    clarifications: ClarificationService,
    source_file: str,
    source_sha256: str,
) -> SquadMatch:
    """Put an identifier disagreement to the operator, or record it for later.

    The default answer is *did not compete*: unanswered, the athlete is excluded.
    That is the safe direction, because a squad member missing from a report is
    visible in the appendix, while a squad member credited with somebody else's
    scores is not visible at all.
    """
    options = tuple(
        f"{aai_id}  {entry_names[aai_id]}  "
        f"({len(by_id.get(aai_id, ()))} entry/entries)"
        for aai_id in hits
    )
    request = ClarificationRequest(
        question=(
            f"VBF athlete {member.name!r} carries AAI id {member.aai_id}, which does "
            f"not appear in {source_file!r}. {len(hits)} entry/entries resemble the "
            f"name [{tier}] but carry different ids. Is one of them this athlete, or "
            "did they not compete?"
        ),
        field_name=_MATCH_FIELD,
        context=(
            f"VBF profile: {member.name}, {member.profile.gender or 'gender unknown'}, "
            f"{member.profile.state or 'state unknown'}, "
            f"DOB {member.profile.dob or 'unknown'}. Answering with an id means the "
            "source document printed the wrong AAI id for this athlete."
        ),
        options=options + ("none of these - the athlete did not compete",),
        record_type="vbf_athlete",
        source_file=source_file,
        source_sha256=source_sha256,
    )

    answer = clarifications.resolve([request]).get(request.key)

    if answer is None:
        logger.warning(
            "%s (%s) is not in this competition by id, but %d entry/entries resemble "
            "the name; excluded pending an answer",
            member.name,
            member.aai_id,
            len(hits),
        )
        return SquadMatch(
            member,
            MatchOutcome.AMBIGUOUS,
            candidates=options,
            detail=(
                f"squad id {member.aai_id} is not in this competition; "
                f"{len(hits)} entry/entries resemble the name [{tier}] under a "
                f"different id ({', '.join(hits[:3])}). Excluded - not counted as "
                "having competed - because a name resemblance is not evidence of "
                "identity when the ids disagree"
            ),
        )

    chosen = answer.strip().split()[0] if answer.strip() else ""
    if chosen not in by_id:
        return SquadMatch(
            member,
            MatchOutcome.ABSENT,
            detail=f"operator answered {answer!r}; treated as not competing",
        )

    return SquadMatch(
        member,
        MatchOutcome.ANSWERED,
        list(by_id[chosen]),
        candidates=options,
        detail=f"operator identified {entry_names[chosen]!r} ({chosen})",
    )


def _most_common(values: Iterable[str]) -> str:
    """The most frequent non-empty value, stable across runs."""
    from collections import Counter

    counted = Counter(v for v in values if v)
    return counted.most_common(1)[0][0] if counted else ""
