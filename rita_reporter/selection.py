"""Which competition to report on, and what happened in it.

Everything here reads the database. Nothing is re-extracted, nothing is
recomputed from a PDF: the masters were loaded into Postgres for exactly this
reason, and a report that parsed the source again could disagree with the
archive it claims to describe.

**"Latest" means most recently ingested, not most recently shot.** A document
uploaded today may be a competition from March, and it is the one the operator
just added and wants a report on. `source_documents.extracted_at` is when the
pipeline read it - written by the pipeline itself, so it is right whether the
document arrived through National Hero or was dropped on the disk by hand.
`loaded_at` is not usable for this: a refresh rewrites it for all 41 documents
at once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from database.connection import fetch_all

__all__ = [
    "Competition", "AthleteRecord", "MatchRecord", "PoolRecord",
    "latest_competition", "competition_by_name", "squad", "vbf_roster",
]


@dataclass(slots=True)
class MatchRecord:
    round: str
    round_order: int
    opponent: str
    score_for: int | None
    score_against: int | None
    won: bool | None
    shoot_off: bool
    is_place_decider: bool

    @property
    def line(self) -> str:
        left = "-" if self.score_for is None else self.score_for
        right = "-" if self.score_against is None else self.score_against
        return f"{left}–{right}"

    @property
    def margin(self) -> int | None:
        if self.score_for is None or self.score_against is None:
            return None
        return self.score_for - self.score_against


@dataclass(slots=True)
class PoolRecord:
    matches_played: int | None
    matches_won: int | None
    total_score: int | None
    arrow_average: float | None
    rank: int | None
    points: float | None


@dataclass(slots=True)
class AthleteRecord:
    """One VBF athlete's whole competition."""

    athlete_id: int
    aai_id: str
    name: str
    gender: str
    state: str
    bow_style: str
    age_level: str
    distance_m: int | None
    event_id: int
    category: str

    qualification_total: int | None = None
    qualification_rank: int | None = None
    qualification_halves: tuple[int | None, int | None] = (None, None)
    entries_in_event: int | None = None
    round_no: int = 1
    #: (round_no, total) for the further rounds of a multi-round competition.
    extra_rounds: list[tuple[int, int | None]] = field(default_factory=list)

    matches: list[MatchRecord] = field(default_factory=list)
    #: False when the athlete placed in the top four but the rounds that
    #: decide those places are not in the archive.
    bracket_on_record: bool = True
    pool: PoolRecord | None = None
    final_position: int | None = None
    medal: str | None = None

    @property
    def wins(self) -> int:
        return sum(1 for m in self.matches if m.won)

    @property
    def losses(self) -> int:
        return sum(1 for m in self.matches if m.won is False)

    @property
    def rank_movement(self) -> int | None:
        """Qualification rank minus final rank. Positive is upward movement.

        Movement of the *ranking*, which is not the same thing as shooting
        better - a seed can climb because the bracket opened up. The reports
        say "moved", never "improved".
        """
        if self.qualification_rank is None or self.final_position is None:
            return None
        return self.qualification_rank - self.final_position

    @property
    def best_round(self) -> str:
        """The furthest round reached, by the shared round vocabulary."""
        if not self.matches:
            return "-"
        return max(self.matches, key=lambda m: m.round_order).round


@dataclass(slots=True)
class Competition:
    competition_id: int
    name: str
    comp_date: date | None
    venue: str
    competition_type: str
    source_document: str
    extracted_at: datetime | None
    events: int = 0
    entries: int = 0

    @property
    def slug(self) -> str:
        keep = "".join(c if c.isalnum() or c in " -_" else "" for c in self.name)
        return " ".join(keep.split())[:70]


def _competition_from(row: dict) -> Competition:
    return Competition(
        competition_id=int(row["competition_id"]),
        name=str(row["name"]),
        comp_date=row["comp_date"],
        venue=str(row["venue"] or ""),
        competition_type=str(row["competition_type"] or ""),
        source_document=str(row["filename"] or ""),
        extracted_at=row.get("extracted_at"),
        events=int(row.get("events") or 0),
        entries=int(row.get("entries") or 0),
    )


_COMPETITION_SQL = """
    select c.competition_id, c.name, c.comp_date, c.venue, c.competition_type,
           d.filename, d.extracted_at,
           (select count(*) from events e
             where e.competition_id = c.competition_id) as events,
           (select count(*) from qualification_results q
             join events e on e.event_id = q.event_id
            where e.competition_id = c.competition_id) as entries
    from competitions c
    join source_documents d on d.source_document_id = c.source_document_id
    where c.scope = 'national'
"""


def latest_competition() -> Competition | None:
    """The national competition whose document was read most recently."""
    rows = fetch_all(_COMPETITION_SQL +
                     " order by d.extracted_at desc nulls last limit 1")
    return _competition_from(rows[0]) if rows else None


def competition_by_name(fragment: str) -> Competition | None:
    """A named competition, for re-running a report on something specific.

    **The venue is matched as well as the name**, because the name often does
    not identify one competition. Three documents are called "2nd NTPC National
    Ranking Archery Tournament"; what tells them apart is Dehradun, Nadiad and
    Bokaro, and the venue is how an operator refers to them. The most recent
    match wins, as it did before.
    """
    rows = fetch_all(
        _COMPETITION_SQL + " and (c.name ilike %s or c.venue ilike %s)"
        " order by c.comp_date desc limit 1",
        (f"%{fragment}%", f"%{fragment}%"))
    return _competition_from(rows[0]) if rows else None


def vbf_roster():
    """The squad, from `Player_Profile_VBF.xlsx` - the same file the reports use.

    No squad name is hard-coded here, exactly as `reporting.squad` intends:
    change the workbook and the reports change.
    """
    from analysis.sources import VBF_PROFILE_SPEC, read_sheet, resolve_sources
    from config import Settings
    from reporting.squad import load_squad

    paths = Settings.from_env().paths
    search = (paths.project_root / "Results", paths.project_root)
    source = resolve_sources(search, (VBF_PROFILE_SPEC,))["vbf_profiles"]
    return load_squad(read_sheet(source)), source.path.name


def squad(competition: Competition, roster=None) -> tuple[list[AthleteRecord],
                                                          list[str]]:
    """The squad's competition, and the names of those who did not enter.

    Matched on the AAI id alone. `reporting.squad` also carries a name-matching
    fallback, and it is right to: it works on entries straight out of a PDF,
    where an id may be misprinted or misread. These rows have already been
    through the correction chain - `fix_misprinted_ids`, `fill_missing_athlete_ids`
    and the identity pins - so by the time a result is in Postgres its id has
    been settled. Matching on anything looser here would be re-litigating a
    question the archive has already answered.

    Absentees are returned as well as entrants: a squad member who did not shoot
    is a fact about the competition, and silently omitting them would make the
    report look like a full turnout.
    """
    if roster is None:
        roster, _ = vbf_roster()
    ids = roster.ids
    if not ids:
        return [], []

    rows = fetch_all("""
        select a.athlete_id, a.aai_id, a.display_name, a.gender,
               a.state_association, e.bow_style, e.gender as event_gender,
               e.age_level, e.distance_m, e.event_id, q.round_no,
               q.total, q.score_1, q.score_2,
               (select count(distinct q2.athlete_id) from qualification_results q2
                 where q2.event_id = e.event_id
                   and q2.round_no = q.round_no) as entries,
               (select count(*) + 1 from qualification_results q3
                 where q3.event_id = e.event_id and q3.round_no = q.round_no
                   and q3.total > q.total) as rank
        from qualification_results q
        join events e on e.event_id = q.event_id
        join athletes a on a.athlete_id = q.athlete_id
        where e.competition_id = %s and a.aai_id = any(%s)
        order by a.display_name, q.round_no
    """, (competition.competition_id, list(ids)))

    # A multi-round competition - a selection trial with Event 1, 2 and 3 - has
    # one row per round. The athlete is one athlete: the first round seeds the
    # record and the rest are kept as extra rounds.
    out: list[AthleteRecord] = []
    by_key: dict[tuple[int, int], AthleteRecord] = {}
    for row in rows:
        key = (int(row["athlete_id"]), int(row["event_id"]))
        existing = by_key.get(key)
        if existing is not None:
            existing.extra_rounds.append((int(row["round_no"] or 0), row["total"]))
            continue
        record = AthleteRecord(
            athlete_id=int(row["athlete_id"]),
            aai_id=str(row["aai_id"] or ""),
            name=str(row["display_name"]),
            gender=str(row["gender"] or row["event_gender"] or ""),
            state=str(row["state_association"] or ""),
            bow_style=str(row["bow_style"]),
            age_level=str(row["age_level"]),
            distance_m=row["distance_m"],
            event_id=int(row["event_id"]),
            category=f"{row['bow_style']} {row['event_gender']} {row['age_level']}",
            qualification_total=row["total"],
            qualification_rank=row["rank"],
            qualification_halves=(row["score_1"], row["score_2"]),
            entries_in_event=row["entries"],
            round_no=int(row["round_no"] or 1),
        )
        by_key[key] = record
        _attach_matches(record)
        _attach_pool(record)
        _attach_final(record)
        _check_bracket(record)
        out.append(record)

    entered = {r.aai_id for r in out}

    # Only athletes who *could* have entered. This competition is a women's
    # tournament, so listing the squad's men as absent would invent a turnout
    # problem that does not exist.
    genders = {str(row["gender"]).strip().lower() for row in fetch_all(
        "select distinct gender from events where competition_id = %s",
        (competition.competition_id,))}
    absent = sorted(
        m.name for m in roster.members
        if m.aai_id not in entered
        and (not genders
             or str(getattr(m.profile, "gender", "") or "").strip().lower()
             in genders))
    return out, absent


def _attach_matches(record: AthleteRecord) -> None:
    for row in fetch_all("""
        select m.round, coalesce(r.sort_order, 99) as sort_order,
               r.is_place_decider,
               case when m.athlete1_id = %(a)s then m.athlete2_name
                    else m.athlete1_name end as opponent,
               case when m.athlete1_id = %(a)s then m.score_1 else m.score_2 end as sf,
               case when m.athlete1_id = %(a)s then m.score_2 else m.score_1 end as sa,
               m.winner_athlete_id, m.went_to_shoot_off
        from elimination_matches m
        left join elimination_rounds r on r.round = m.round
        where m.event_id = %(e)s and %(a)s in (m.athlete1_id, m.athlete2_id)
        order by sort_order
    """, {"a": record.athlete_id, "e": record.event_id}):
        won = (None if row["winner_athlete_id"] is None
               else row["winner_athlete_id"] == record.athlete_id)
        record.matches.append(MatchRecord(
            round=str(row["round"]),
            round_order=int(row["sort_order"]),
            opponent=str(row["opponent"] or "-"),
            score_for=row["sf"], score_against=row["sa"], won=won,
            shoot_off=bool(row["went_to_shoot_off"]),
            is_place_decider=bool(row["is_place_decider"]),
        ))


def _check_bracket(record: AthleteRecord) -> None:
    """Did the recorded matches actually produce the recorded placing?

    Some source documents print the medal table and the early rounds but not
    the semi-finals and final. An athlete then appears with one won match and
    a silver medal, which reads as an error in the report rather than a gap in
    the document. Detecting it lets the report say which it is.
    """
    if record.final_position is None or record.final_position > 4:
        return
    decisive = fetch_all("""
        select 1 from elimination_matches m
        join elimination_rounds r on r.round = m.round
        where m.event_id = %s and %s in (m.athlete1_id, m.athlete2_id)
          and coalesce(r.decides_position_to, 99) <= 4
        limit 1
    """, (record.event_id, record.athlete_id))
    record.bracket_on_record = bool(decisive)


def _attach_pool(record: AthleteRecord) -> None:
    rows = fetch_all("""
        select matches_played, matches_won, total_score, arrow_average,
               event_2_rank, event_2_total_points
        from round_robin_standings
        where event_id = %s and athlete_id = %s
    """, (record.event_id, record.athlete_id))
    if rows:
        row = rows[0]
        record.pool = PoolRecord(
            matches_played=row["matches_played"], matches_won=row["matches_won"],
            total_score=row["total_score"],
            arrow_average=(float(row["arrow_average"])
                           if row["arrow_average"] is not None else None),
            rank=row["event_2_rank"],
            points=(float(row["event_2_total_points"])
                    if row["event_2_total_points"] is not None else None),
        )


def _attach_final(record: AthleteRecord) -> None:
    rows = fetch_all("""
        select position, medal from final_ranks
        where event_id = %s and athlete_id = %s
    """, (record.event_id, record.athlete_id))
    if rows:
        record.final_position = rows[0]["position"]
        record.medal = rows[0]["medal"]
