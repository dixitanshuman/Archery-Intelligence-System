"""Load World Archery results from the harvest cache straight into Postgres.

**Postgres is the working store for international results, not a projection of
files.** The national side keeps its Excel masters as the system of record
because they are hand-corrected; the international side is machine-harvested and
never edited by hand, so there is nothing an intermediate file adds. It only
adds a step that has to be rerun, a 165 MB CSV to regenerate, and a chance for
the two to disagree.

So the path is: harvest cache -> Postgres. Spreadsheets are produced on demand
by :mod:`database.export_international` when somebody wants to look at one, and
are outputs rather than inputs.

The parsing is not duplicated. Every row still comes from the generators in
:mod:`scrapers.worldarchery.build` - the same code that writes the files - read
here into the database instead of onto disk. One reader, two destinations.

**Corrections belong in SQL.** Because nothing is loaded from a file, fixing a
row means updating the table, not editing a spreadsheet and pushing it again. A
reload is an upsert on each table's natural key, so it updates in place and adds
what is new; it will overwrite a hand-made correction to a harvested column,
which is the trade for being able to re-run it safely.

    python -m database.international              # load everything
    python -m database.international --no-arrows  # skip the two large tables
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import psycopg

from database.connection import connect
from scrapers.worldarchery import build
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import DEFAULT_CACHE

__all__ = ["InternationalLoader"]

#: Rows per round trip. Large enough that per-statement overhead stops
#: mattering, small enough that a failure names a useful amount of context.
BATCH = 5_000


def _named(columns: Sequence[str], rows: Iterable[Sequence]) -> Iterator[dict]:
    """Pair each generated row with its column names."""
    for row in rows:
        yield dict(zip(columns, row))


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _yes(value: Any) -> bool:
    return str(value or "").strip().lower() == "yes"


def _date(value: Any) -> date | None:
    """``DD-MM-YYYY``, as the builder writes dates."""
    text = _text(value)
    if not text:
        return None
    parts = text.split("-")
    if len(parts) != 3:
        return None
    try:
        day, month, year = (int(part) for part in parts)
        return date(year, month, day)
    except (TypeError, ValueError):
        return None


def _chunks(rows: Iterable[Sequence], size: int = BATCH) -> Iterator[list]:
    batch: list = []
    for row in rows:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


class InternationalLoader:
    """Fills the ``wa_*`` tables from the harvest cache."""

    def __init__(self, conn: psycopg.Connection, cache: ResponseCache, *,
                 only: set[int] | None = None) -> None:
        """*only* restricts the load to those competition ids.

        Filtering `_meta` is all it takes: every generator in
        :mod:`scrapers.worldarchery.build` skips a competition it has no meta
        for, so one filter scopes qualification, matches, placings, arrows and
        the profile aggregation together and none of them can be forgotten.

        Without it the loader rebuilds the whole archive, which is right after a
        parser change and wasteful for an incremental update - the two arrow
        tables alone are 3.9 million rows.
        """
        self._conn = conn
        self._cache = cache
        self._only = only
        meta = build._meta(cache)
        self._meta = ({k: v for k, v in meta.items() if k in only}
                      if only is not None else meta)
        self.counts: dict[str, int] = {}

    def _write(self, label: str, sql: str, rows: Iterable[Sequence]) -> None:
        total = 0
        with self._conn.cursor() as cur:
            for batch in _chunks(rows):
                cur.executemany(sql, batch)
                total += len(batch)
        self._conn.commit()
        self.counts[label] = total

    # -- dimensions --------------------------------------------------------

    def load_competitions(self, keep: set[int] | None = None) -> None:
        """One row per competition that actually produced results.

        ``build._meta`` has already dropped the excluded ones - the 1440 round
        and the Antalya experiment - so anything absent from it is absent here
        too, and no exclusion has to be repeated.

        It is not, however, a list of competitions worth storing: it is the
        whole catalogue, back to 1931 and including every event that ran only
        para, team or barebow categories. Loading it wholesale put 710 rows in a
        table that should hold 218. *keep* restricts it to the competitions the
        result generators actually reached; ``load`` computes that set first,
        which is why events are collected before competitions are written.
        """
        def rows() -> Iterator[tuple]:
            for competition in self._meta.values():
                if keep is not None and competition.id not in keep:
                    continue
                if self._only is not None and competition.id not in self._only:
                    continue
                start = _date(competition.date)
                venue = competition.venue or ""
                place, _, country = venue.partition(", ")
                yield (competition.id, competition.name, start,
                       _text(place), _text(country), _text(venue),
                       _text(competition.level), _text(competition.sub_level),
                       start.year if start else None)

        self._write("wa_competitions", """
            insert into wa_competitions (wa_competition_id, name, start_date,
                place, country, venue, level, sub_level, season)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            on conflict (wa_competition_id) do update set
                name = excluded.name, start_date = excluded.start_date,
                place = excluded.place, country = excluded.country,
                venue = excluded.venue, level = excluded.level,
                sub_level = excluded.sub_level, season = excluded.season
        """, rows())

    def collect_events(self) -> dict[tuple[int, str], tuple]:
        """Every category that produced a result, keyed by competition and code."""
        seen: dict[tuple[int, str], tuple] = {}
        for row in _named(build.QUAL_COLUMNS,
                          build._qualification_rows(self._cache, self._meta)):
            key = (_int(row["wa_competition_id"]), _text(row["Category Code"]))
            if key in seen or key[0] is None or key[1] is None:
                continue
            distance = _text(row["Event Distance"]) or ""
            seen[key] = (key[0], key[1], _text(row["Event Name"]) or "",
                         _text(row["Gender"]) or "",
                         _text(row["Event Level"]) or "",
                         _int(distance.replace("m", "")))
        # A category can hold a bracket and no qualification standings, so the
        # matches are read too rather than assuming qualification covers every
        # event.
        for row in _named(build.ELIM_COLUMNS,
                          build._elimination_rows(self._cache, self._meta)):
            key = (_int(row["wa_competition_id"]), _text(row["Category Code"]))
            if key in seen or key[0] is None or key[1] is None:
                continue
            distance = _text(row["Event Distance"]) or ""
            seen[key] = (key[0], key[1], _text(row["Event Name"]) or "",
                         _text(row["Gender"]) or "",
                         _text(row["Event Level"]) or "",
                         _int(distance.replace("m", "")))

        return seen

    def load_events(self, seen: dict[tuple[int, str], tuple]) -> None:
        self._write("wa_events", """
            insert into wa_events (wa_competition_id, category_code, bow_style,
                gender, age_level, distance_m)
            values (%s,%s,%s,%s,%s,%s)
            on conflict (wa_competition_id, category_code) do update set
                bow_style = excluded.bow_style, gender = excluded.gender,
                age_level = excluded.age_level, distance_m = excluded.distance_m
        """, seen.values())

    def load_athletes(self) -> None:
        """Every archer, from the same aggregation the profile export uses.

        ``athlete_id`` is deliberately never written. Linking a World Archery
        athlete to the national roster is an identity decision, not a load step,
        and this project has already learned once what happens when identities
        are matched on resemblance. A separate reviewed pass fills it, and this
        loader must not undo that - which is why the upsert below lists every
        column except that one.
        """
        def rows() -> Iterator[tuple]:
            for row in _named(build.PROFILE_COLUMNS,
                              build._profile_rows(self._cache, self._meta)):
                identifier = _text(row["wa_athlete_id"])
                if identifier:
                    yield (identifier, _text(row["Name"]) or "",
                           _text(row["NOC"]), _date(row["First Seen"]),
                           _date(row["Last Seen"]))

        self._write("wa_athletes", """
            insert into wa_athletes (wa_athlete_id, name, noc, first_seen, last_seen)
            values (%s,%s,%s,%s,%s)
            on conflict (wa_athlete_id) do update set
                name = excluded.name, noc = excluded.noc,
                first_seen = least(wa_athletes.first_seen, excluded.first_seen),
                last_seen  = greatest(wa_athletes.last_seen, excluded.last_seen)
        """, rows())

    # -- results -----------------------------------------------------------

    def _event_ids(self) -> dict[tuple[int, str], int]:
        """(competition, category) -> event id.

        Rows arrive as dicts - :func:`database.connection.connect` chooses that
        deliberately - so they are read by name. Unpacking one positionally
        yields its keys, which fails confusingly.
        """
        with self._conn.cursor() as cur:
            cur.execute("select wa_competition_id, category_code, wa_event_id "
                        "from wa_events")
            return {
                (int(row["wa_competition_id"]), str(row["category_code"])):
                    int(row["wa_event_id"])
                for row in cur.fetchall()
            }

    def load_qualification(self) -> None:
        events = self._event_ids()

        def rows() -> Iterator[tuple]:
            for row in _named(build.QUAL_COLUMNS,
                              build._qualification_rows(self._cache, self._meta)):
                event = events.get((_int(row["wa_competition_id"]) or -1,
                                    _text(row["Category Code"]) or ""))
                athlete = _text(row["wa_athlete_id"])
                if event is None or athlete is None:
                    continue
                yield (event, athlete, _int(row["Rank"]), _int(row["Total"]),
                       _int(row["Gold Count"]), _text(row["Gold Header"]),
                       _int(row["X Count"]), _text(row["X Header"]),
                       _int(row["Score 1"]), _int(row["Score 2"]),
                       _int(row["Distances Recorded"]))

        self._write("wa_qualification", """
            insert into wa_qualification (wa_event_id, wa_athlete_id, rank, total,
                gold_count, gold_header, x_count, x_header, score_1, score_2,
                distances_recorded)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            on conflict (wa_event_id, wa_athlete_id) do update set
                rank = excluded.rank, total = excluded.total,
                gold_count = excluded.gold_count, gold_header = excluded.gold_header,
                x_count = excluded.x_count, x_header = excluded.x_header,
                score_1 = excluded.score_1, score_2 = excluded.score_2,
                distances_recorded = excluded.distances_recorded
        """, rows())

    def load_matches(self) -> None:
        events = self._event_ids()

        def rows() -> Iterator[tuple]:
            for row in _named(build.ELIM_COLUMNS,
                              build._elimination_rows(self._cache, self._meta)):
                event = events.get((_int(row["wa_competition_id"]) or -1,
                                    _text(row["Category Code"]) or ""))
                key = _text(row["Match Key"])
                if event is None or key is None:
                    continue
                yield (event, key, _text(row["Round"]) or "Lower bracket",
                       _int(row["Phase"]), _text(row["Match Mode"]) or "Total",
                       _text(row["wa-id1"]), _text(row["wa-id2"]),
                       _int(row["seed1"]), _int(row["seed2"]),
                       _int(row["score 1"]), _int(row["score 2"]),
                       _yes(row["shoot-off"]),
                       _text(row["shoot-off archer1"]),
                       _text(row["shoot-off archer2"]),
                       _text(row["wa-winner"]), _yes(row["bye"]),
                       _text(row["irm1"]), _text(row["irm2"]))

        self._write("wa_elimination_matches", """
            insert into wa_elimination_matches (wa_event_id, match_key, round,
                phase, match_mode, athlete_1, athlete_2, seed_1, seed_2,
                score_1, score_2, went_to_shoot_off, shoot_off_1, shoot_off_2,
                winner, is_bye, irm_1, irm_2)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            on conflict (match_key) do update set
                round = excluded.round, phase = excluded.phase,
                match_mode = excluded.match_mode,
                athlete_1 = excluded.athlete_1, athlete_2 = excluded.athlete_2,
                seed_1 = excluded.seed_1, seed_2 = excluded.seed_2,
                score_1 = excluded.score_1, score_2 = excluded.score_2,
                went_to_shoot_off = excluded.went_to_shoot_off,
                shoot_off_1 = excluded.shoot_off_1,
                shoot_off_2 = excluded.shoot_off_2,
                winner = excluded.winner, is_bye = excluded.is_bye,
                irm_1 = excluded.irm_1, irm_2 = excluded.irm_2
        """, rows())

    def load_final_ranks(self) -> None:
        events = self._event_ids()

        def rows() -> Iterator[tuple]:
            for row in _named(build.RANK_COLUMNS,
                              build._ranking_rows(self._cache, self._meta)):
                event = events.get((_int(row["wa_competition_id"]) or -1,
                                    _text(row["Category Code"]) or ""))
                athlete = _text(row["wa_athlete_id"])
                position = _int(row["Position"])
                if event is None or athlete is None or position is None:
                    continue
                yield (event, athlete, position, _text(row["Medal"]))

        self._write("wa_final_ranks", """
            insert into wa_final_ranks (wa_event_id, wa_athlete_id, position, medal)
            values (%s,%s,%s,%s)
            on conflict (wa_event_id, wa_athlete_id) do update set
                position = excluded.position, medal = excluded.medal
        """, rows())

    # -- arrows ------------------------------------------------------------

    def _clear_arrows(self, cur, table: str, scoped_delete: str) -> None:
        """Empty the arrow rows this load is about to replace.

        An arrow carries no natural key worth indexing - the match key plus set
        and arrow number would do, but maintaining a unique index over millions
        of immutable rows costs more than replacing them. So arrows are cleared
        and rewritten rather than upserted.

        *What* is cleared is the whole point. A full rebuild truncates; an
        incremental run deletes only the competitions it is reloading, because
        truncating 3.9 million rows to add one competition would be both slow
        and a needless moment where the archive is empty.
        """
        if self._only is None:
            cur.execute(f"truncate {table}")
        else:
            cur.execute(scoped_delete, (list(self._only),))

    def load_match_arrows(self) -> None:
        """A million arrows, streamed through ``copy``.

        Replaced wholesale rather than upserted. An arrow has no natural key
        worth carrying, and it is immutable once published - if one changes, the
        match was rescored and the whole match should be reloaded anyway.
        """
        with self._conn.cursor() as cur:
            cur.execute("select match_key, wa_match_id from wa_elimination_matches "
                        "where match_key is not null")
            matches = {str(row["match_key"]): int(row["wa_match_id"])
                       for row in cur.fetchall()}

            self._clear_arrows(
                cur, "wa_match_arrows", """
                    delete from wa_match_arrows a
                    using wa_elimination_matches m, wa_events e
                    where a.wa_match_id = m.wa_match_id
                      and e.wa_event_id = m.wa_event_id
                      and e.wa_competition_id = any(%s)
                """)
            total = orphaned = 0
            with cur.copy("copy wa_match_arrows (wa_match_id, wa_athlete_id, "
                          "set_no, arrow_no, arrow, arrow_value, set_total, "
                          "is_shoot_off) from stdin") as copy:
                for row in _named(build.ELIM_ARROW_COLUMNS,
                                  build._arrow_rows(self._cache, self._meta)):
                    match_id = matches.get(_text(row["Match Key"]) or "")
                    if match_id is None:
                        orphaned += 1
                        continue
                    copy.write_row((
                        match_id, _text(row["wa_athlete_id"]),
                        _int(row["Set No"]), _int(row["Arrow No"]),
                        _text(row["Arrow"]) or "?", _int(row["Arrow Value"]),
                        _int(row["Set Total"]), _yes(row["Is Shoot-off"]),
                    ))
                    total += 1
        self._conn.commit()
        self.counts["wa_match_arrows"] = total
        if orphaned:
            self.counts["wa_match_arrows (orphaned)"] = orphaned

    def load_qualification_arrows(self) -> None:
        """The qualification scorecards, also through ``copy``."""
        events = self._event_ids()
        with self._conn.cursor() as cur:
            self._clear_arrows(
                cur, "wa_qualification_arrows", """
                    delete from wa_qualification_arrows a
                    using wa_events e
                    where a.wa_event_id = e.wa_event_id
                      and e.wa_competition_id = any(%s)
                """)
            total = orphaned = 0
            with cur.copy("copy wa_qualification_arrows (wa_event_id, "
                          "wa_athlete_id, distance_no, end_no, arrow_no, arrow, "
                          "arrow_value, end_total, running_total, distance_score) "
                          "from stdin") as copy:
                for row in _named(build.QUAL_ARROW_COLUMNS,
                                  build._qualification_arrow_rows(
                                      self._cache, self._meta)):
                    event = events.get((_int(row["wa_competition_id"]) or -1,
                                        _text(row["Category Code"]) or ""))
                    athlete = _text(row["wa_athlete_id"])
                    if event is None or athlete is None:
                        orphaned += 1
                        continue
                    copy.write_row((
                        event, athlete, _int(row["Distance No"]),
                        _int(row["End No"]), _int(row["Arrow No"]),
                        _text(row["Arrow"]) or "?", _int(row["Arrow Value"]),
                        _int(row["End Total"]), _int(row["Running Total"]),
                        _int(row["Distance Score"]),
                    ))
                    total += 1
        self._conn.commit()
        self.counts["wa_qualification_arrows"] = total
        if orphaned:
            self.counts["wa_qualification_arrows (orphaned)"] = orphaned

    # -- driver ------------------------------------------------------------

    def load(self, *, arrows: bool = True) -> dict[str, int]:
        """Everything in scope, in dependency order.

        Every statement is an upsert or a scoped replace, so this is safe to
        run repeatedly: a second run over the same competitions changes
        nothing. `wa_athletes.aai_id` is never written here, so the roster
        links survive any number of loads.
        """
        # Events are collected before anything is written, because the set of
        # competitions worth storing is exactly the set they reference.
        events = self.collect_events()
        self.load_competitions(keep={competition for competition, _ in events})
        self.load_events(events)
        self.load_athletes()
        self.load_qualification()
        self.load_matches()
        self.load_final_ranks()
        if arrows:
            self.load_match_arrows()
            self.load_qualification_arrows()
        return self.counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--no-arrows", action="store_true",
                        help="skip the two arrow tables, much the largest")
    args = parser.parse_args(argv)

    if not args.cache.exists():
        print(f"No harvest cache at {args.cache}. Run the harvester first:")
        print("   python scrape_world_archery.py --results")
        return 1

    rule = "=" * 72
    print(f"\n{rule}\nLOADING INTERNATIONAL RESULTS -> POSTGRES\n{rule}")
    with ResponseCache(args.cache) as cache, connect() as conn:
        counts = InternationalLoader(conn, cache).load(arrows=not args.no_arrows)
    for table, count in counts.items():
        print(f"  {count:>12,}  {table}")
    print(rule + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
