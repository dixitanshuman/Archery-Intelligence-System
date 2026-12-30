"""Build every document, refuse a bad publish, write the good one in one transaction.

Plan 2 adds `push` to the site project; until then a publish is local only.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from psycopg.types.json import Jsonb

from database.connection import connect, fetch_one
from webapp_publisher.context import (load_as_of, load_people, load_vbf_ids, load_world_lines,
                                      load_world_ranks)
from webapp_publisher.conditions import measure
from webapp_publisher.documents.archer import build_archer_document
from webapp_publisher.documents.cards import build_cards
from webapp_publisher.documents.champions import load_arrow_benchmarks, load_champions
from webapp_publisher.documents.competition import build_competitions, load_competitions, load_weather
from webapp_publisher.documents.home import build_home, load_latest
from webapp_publisher.documents.leaderboard import (active_filters, build_leaderboards,
                                                     build_workings, leaderboard_index)
from webapp_publisher.documents.medal_race import build_races, load_medals
from webapp_publisher.documents.lineup import build_lineup
from webapp_publisher.documents.method import build_method
from webapp_publisher.documents.national_ranking import load_national_ranking
from webapp_publisher.documents.search import build_search_index
from webapp_publisher.documents.squad import build_squad
from webapp_publisher.documents.talent import build_talent
from webapp_publisher.documents.watchlist import build_watchlist
from webapp_publisher.facts import load_facts
from webapp_publisher import history as rating_history, movement
from webapp_publisher.rating import ratings_from_pipeline, run_pipeline, workings_from_pipeline
from webapp_publisher.standing import build_standings

SITE_LIMIT_BYTES = 512 * 1024 * 1024
SIZE_CEILING = 0.8
MAX_ARCHER_DROP = 0.02
MAX_UNRATED_SHARE = 0.01
REQUIRED_ARCHER_KEYS = frozenset({"aai_id", "name", "categories"})
#: Portraits the site serves itself (the CSP allows only its own images): <AAI id>.jpg.
PHOTOS_DIR = Path(__file__).resolve().parents[1] / "webapp" / "public" / "photos"


#: A portrait's formats, preferred first: a cut-out (transparent WebP or PNG) over a plain photo.
PHOTO_FORMATS = (".webp", ".png", ".jpg")


def tracked_photos(photos_dir: Path = PHOTOS_DIR) -> set[str] | None:
    """The portrait file names committed to git, or None when git can't say.

    The site is built from the repository, so a portrait that sits only on this
    machine is never served: linking to it would show a broken image.
    """
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--", "."], cwd=photos_dir,
                             capture_output=True, check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {Path(name).name for name in out.decode().split("\0") if name}


def add_photos(archer_docs: list[dict], photos_dir: Path = PHOTOS_DIR,
               tracked: set[str] | None = None) -> int:
    """Point each archer document at its portrait when the file exists; None otherwise.

    With ``tracked``, only those file names count: a portrait not committed to git
    is not on the site.
    """
    found: dict[str, str] = {}
    if photos_dir.is_dir():
        for p in photos_dir.iterdir():
            if tracked is not None and p.name not in tracked:
                continue
            ext = p.suffix.lower()
            if ext in PHOTO_FORMATS and (p.stem not in found or PHOTO_FORMATS.index(ext) < PHOTO_FORMATS.index(found[p.stem])):
                found[p.stem] = ext
    for doc in archer_docs:
        ext = found.get(doc["aai_id"])
        doc["photo"] = f"/photos/{doc['aai_id']}{ext}" if ext else None
    return len(set(found) & {d["aai_id"] for d in archer_docs})


@dataclass(frozen=True, slots=True)
class Document:
    kind: str
    key: str
    filter: str
    doc: dict

    def payload(self) -> str:
        return json.dumps(self.doc, separators=(",", ":"), ensure_ascii=False, default=str)


def unrated_pairs(archers: list[Document], rated: set[tuple[str, str]]) -> list[tuple[str, str]]:
    """Rated pairs whose document has no matching category with a real rating.

    Unrated when the archer has no document, or no category with that key, or the
    category's rating is missing, or its final_points is None.
    """
    by_key = {d.key: d.doc for d in archers}

    def is_rated(aai: str, cat: str) -> bool:
        doc = by_key.get(aai)
        if doc is None:
            return False
        for c in doc.get("categories", []):
            if c.get("key") == cat:
                rating = c.get("rating")
                return bool(rating) and rating.get("final_points") is not None
        return False

    return sorted((aai, cat) for aai, cat in rated if not is_rated(aai, cat))


def guard(documents: list[Document], *, previous_archers: int | None,
          rated: set[tuple[str, str]], limit_bytes: int = SITE_LIMIT_BYTES) -> list[str]:
    """Reasons to refuse this publish. Empty means it may be written."""
    reasons: list[str] = []
    archers = [d for d in documents if d.kind == "archer"]
    if previous_archers and len(archers) < previous_archers * (1 - MAX_ARCHER_DROP):
        reasons.append(f"{len(archers)} archer documents against {previous_archers} last time: "
                       f"more than {MAX_ARCHER_DROP:.0%} lost.")
    malformed = [d.key for d in archers if not REQUIRED_ARCHER_KEYS <= d.doc.keys()]
    if malformed:
        reasons.append(f"{len(malformed)} archer document(s) missing required keys, e.g. {malformed[0]}.")
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    if size > limit_bytes * SIZE_CEILING:
        reasons.append(f"{size / 1e6:.1f} MB would take the site project past 80% of its limit.")
    unrated = unrated_pairs(archers, rated)
    if rated and len(unrated) > len(rated) * MAX_UNRATED_SHARE:
        reasons.append(f"{len(unrated)} archer(s) the pipeline rated have no document or no rating "
                       f"in it, e.g. {unrated[0][0]} {unrated[0][1]}.")
    return reasons


def build_documents(today: date, since: str | None = None,
                    with_history: bool = True) -> tuple[list[Document], dict, set[tuple[str, str]]]:
    started = time.monotonic()
    facts = load_facts()
    people = load_people(facts.archers())
    output = run_pipeline(today)
    ratings = ratings_from_pipeline(output)
    workings = workings_from_pipeline(output)
    # The movement (+/-/=) since the latest competition, or the one named by --since.
    reference = movement.reference_competition(output, since)
    moved = 0
    if reference is not None:
        moved = movement.attach(ratings, ratings_from_pipeline(run_pipeline(today, before=reference.day)))
    since_doc = movement.describe(reference) if reference is not None else None
    # Peak, Consistency and Form at each quarter end: one pipeline run per point.
    histories = (rating_history.build_history(today, ratings, rating_history.rate_as_of)
                 if with_history else {})
    ranks, lines, vbf = load_world_ranks(), load_world_lines(), load_vbf_ids()

    rounds, matches, rr = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in facts.rounds:
        rounds[r.aai_id].append(r)
    for m in facts.matches:
        matches[m.aai_id].append(m)
    for x in facts.round_robin:
        rr[x.aai_id].append(x)
    standings = build_standings(facts.rounds)
    conditions = measure(facts.rounds)

    champions = load_champions()
    no_medals = {"gold": 0, "silver": 0, "bronze": 0}
    archer_docs = [
        build_archer_document(person, rounds[aai], matches[aai], rr[aai], ratings=ratings,
                              world_rank=ranks.get(aai), lines=lines,
                              medals=facts.medals.get(aai, no_medals), vbf=aai in vbf, today=today,
                              standings=standings, conditions=conditions, champions=champions,
                              histories=histories)
        for aai, person in sorted(people.items())
    ]
    photos = add_photos(archer_docs, tracked=tracked_photos())
    for d in archer_docs:
        d["movement_since"] = since_doc
    documents = [Document("archer", d["aai_id"], "all", d) for d in archer_docs]
    documents.append(Document("page", "search", "all", build_search_index(archer_docs)))
    boards = build_leaderboards(archer_docs, active_filters(facts.rounds, today=today))
    for _key, _value, board in boards:
        board["movement_since"] = since_doc
    documents.extend(Document("leaderboard", key, value, board) for key, value, board in boards)
    documents.append(Document("leaderboard", "index", "all", leaderboard_index(boards)))
    documents.extend(Document("leaderboard", key, "all", doc) for key, doc in build_workings(boards, workings))
    latest, podium_rows = load_latest()
    documents.append(Document("page", "home", "all", build_home(latest, podium_rows, boards, ratings, vbf)))
    unrecorded = load_people(vbf - set(people))
    squad = build_squad(archer_docs, boards, [{"id": p.aai_id, "name": p.name} for p in unrecorded.values()])
    squad["watch"] = build_watchlist(archer_docs, today)
    squad["lineup"] = build_lineup(archer_docs, boards)
    documents.append(Document("page", "squad", "all", squad))
    documents.append(Document("page", "method", "all", build_method(lines)))
    documents.append(Document("page", "champions", "all", champions))
    documents.append(Document("page", "arrow-benchmarks", "all", load_arrow_benchmarks()))
    cards = build_cards(archer_docs, boards)
    documents.append(Document("page", "cards", "all", cards))
    talent = build_talent(archer_docs)
    documents.append(Document("page", "talent", "all", talent))
    competitions, events = load_competitions()
    competition_docs, competition_index = build_competitions(
        competitions, events, facts.rounds, conditions,
        {a: {"name": p.name, "state": p.state, "vbf": a in vbf} for a, p in people.items()}, load_weather(competitions))
    documents.extend(Document("competition", key, "all", doc) for key, doc in competition_docs)
    documents.append(Document("page", "competitions", "all", competition_index))
    national_ranking = load_national_ranking(vbf)
    documents.append(Document("page", "national-ranking", "all", national_ranking))
    medals = load_medals()
    racers = {**people, **load_people({m.aai_id for m in medals} - set(people))}
    documents.extend(Document("page", key, "all", race) for key, race in build_races(
        medals, {a: {"name": p.name, "state": p.state, "vbf": a in vbf} for a, p in racers.items()}))
    notes = {
        "archers": len(archer_docs),
        "facts_without_person": len(facts.archers() - set(people)),
        "rated": len(ratings),
        "movement_since": since_doc and f"{since_doc['competition']} ({since_doc['day']})",
        "ratings_moved": moved,
        "history_lines": len(histories),
        "vbf": len(vbf),
        "photos": photos,
        "leaderboards": len(boards),
        "medals_raced": len(medals),
        "ranking_events": f"{len(national_ranking['events'])} ({len(national_ranking['missing'])} without a bracket)",
        "competitions": len(competition_docs),
        "talent": len(talent["rows"]),
        "cards": len(cards["cards"]),
        "weather": sum(1 for _, d in competition_docs if d["weather"]),
        "seconds": round(time.monotonic() - started, 1),
    }
    return documents, notes, set(ratings)


def _write(documents: list[Document], notes: dict, as_of: dict) -> int:
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    with connect() as conn:
        run_id = conn.execute(
            "insert into webapp.publish_runs (national_as_of, world_as_of) values (%s, %s) "
            "returning run_id", (as_of.get("national_as_of"), as_of.get("world_as_of"))
        ).fetchone()["run_id"]
        conn.execute("delete from webapp.documents")
        with conn.cursor() as cur:
            with cur.copy("copy webapp.documents (kind, key, filter, doc, run_id) from stdin") as copy:
                for d in documents:
                    copy.write_row((d.kind, d.key, d.filter, d.payload(), run_id))
        conn.execute(
            "update webapp.publish_runs set finished_at = now(), documents = %s, bytes = %s, "
            "notes = %s where run_id = %s", (len(documents), size, Jsonb(notes), run_id))
    return run_id


def publish(*, today: date, dry_run: bool, since: str | None = None, with_history: bool = True) -> int:
    documents, notes, rated = build_documents(today, since, with_history)
    previous = fetch_one("select count(*) as n from webapp.documents where kind = 'archer'")
    reasons = guard(documents, previous_archers=(previous or {}).get("n") or None, rated=rated)
    archers = [d for d in documents if d.kind == "archer"]
    notes = {**notes, "unrated": len(unrated_pairs(archers, rated))}
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    print(f"  documents : {len(documents)}  ({size / 1e6:.1f} MB)")
    for key, value in notes.items():
        print(f"  {key:<20}: {value}")
    if reasons:
        print("\n  REFUSED - nothing was written:")
        for reason in reasons:
            print(f"    - {reason}")
        return 3
    if dry_run:
        print("\n  Dry run: nothing written.")
        return 0
    run_id = _write(documents, {**notes, "bytes": size}, load_as_of())
    print(f"\n  Published run {run_id}.")
    return 0


def status() -> int:
    row = fetch_one("select run_id, finished_at, national_as_of, world_as_of, documents, bytes "
                    "from webapp.publish_runs where finished_at is not null "
                    "order by run_id desc limit 1")
    if not row:
        print("  No publish yet. Run: python -m webapp_publisher")
        return 0
    def day(value) -> str:
        return f"{value:%d %b %Y}" if value else "unknown"

    print(f"  last publish : run {row['run_id']} at {row['finished_at']:%Y-%m-%d %H:%M}")
    print(f"  documents    : {row['documents']} ({(row['bytes'] or 0) / 1e6:.1f} MB)")
    print(f"  national as of {day(row['national_as_of'])} · world as of {day(row['world_as_of'])}")
    return 0
