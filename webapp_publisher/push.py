"""Copy the newest local publish to the site project, whole.

    python -m webapp_publisher push --to staging   copy the latest publish to the testing site
    python -m webapp_publisher push                copy it to the live site (BullsAi)
    python -m webapp_publisher push --dry-run      say what would move

A copy, not a rebuild: the numbers the site serves are the ones that were checked
locally by ``publish``'s guards. The whole set moves in one transaction, so the
site never serves a half-written publish.
"""

from __future__ import annotations

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from database.connection import connect
from webapp_publisher import migrate


class PushError(RuntimeError):
    """A push that must not happen, said plainly."""


def copy_columns() -> tuple[str, ...]:
    return ("kind", "key", "filter", "doc", "run_id")


def row_for(row: tuple, *, run_id: int) -> tuple:
    kind, key, filter_, doc = row
    return (kind, key, filter_, doc, run_id)


#: Documents entered on the site by hand, which no publish builds: a push leaves them where they are.
#: ``vbf-joined`` holds the day each squad member joined VBF, read from the Sportwise Roster. It is personal
#: data in a public repository's reach, so it lives in the site database and nowhere in the code.
KEPT = ("vbf-joined",)

#: Documents still being reviewed on the testing site: the daily push builds them but does not send them to the
#: live site. Take a document off this list as part of its go-live.
HELD = ("national-ranking",)


def held_for(target: str) -> list[str]:
    return list(HELD) if target == "live" else []


INSERT_RUN = ("insert into webapp.publish_runs (national_as_of, world_as_of, documents, bytes, notes) "
              "values (%s, %s, %s, %s, %s) returning run_id")


def run_params(source: dict) -> tuple:
    """The insert's parameters, from a ``latest_run`` row (dict_row hands back ``notes`` as a dict)."""
    return (source["national_as_of"], source["world_as_of"], source["documents"],
            source["bytes"], Jsonb(source["notes"]))


def latest_run(conn) -> dict | None:
    return conn.execute(
        "select run_id, documents, bytes, national_as_of, world_as_of, notes "
        "from webapp.publish_runs where finished_at is not null "
        "order by run_id desc limit 1").fetchone()


def check_source(row: dict | None) -> dict:
    if row is None:
        raise PushError("There is no finished publish to push. Run `python -m webapp_publisher` first.")
    if not row.get("documents"):
        raise PushError(f"Run {row['run_id']} holds 0 documents. Nothing will be pushed over a live site.")
    return row


def push(*, dry_run: bool, target: str = "live") -> int:
    with connect() as local:
        source = check_source(latest_run(local))
        print(f"  source   : run {source['run_id']}, {source['documents']} documents "
              f"({(source['bytes'] or 0) / 1e6:.1f} MB)")
        print(f"  target   : {target}")
        if dry_run:
            print("\n  Dry run: nothing pushed.")
            return 0
        held = held_for(target)
        waiting = local.execute("select count(*) as n from webapp.documents where run_id = %s and kind = 'page' "
                                "and key = any(%s)", (source["run_id"], held)).fetchone()["n"]
        sending = {**source, "documents": source["documents"] - waiting}
        if waiting:
            print(f"  held back: {', '.join(held)} (testing site only until go-live)")
        url = migrate.site_url(target)
        # psycopg commits when this block exits normally and rolls back when it raises,
        # so every check that must stop the push sits inside it.
        with psycopg.connect(url, row_factory=dict_row) as site:
            run_id = site.execute(INSERT_RUN, run_params(sending)).fetchone()["run_id"]
            site.execute("delete from webapp.documents where not (kind = 'page' and key = any(%s))", (list(KEPT),))
            # A document belongs to the run that is live, so the ones kept move to this one.
            site.execute("update webapp.documents set run_id = %s", (run_id,))
            with local.cursor() as read, site.cursor() as write:
                read.execute("select kind, key, filter, doc::text as doc from webapp.documents "
                             "where run_id = %s and not (kind = 'page' and key = any(%s))", (source["run_id"], held))
                with write.copy("copy webapp.documents (kind, key, filter, doc, run_id) "
                                "from stdin") as copy:
                    for row in read:
                        copy.write_row(row_for((row["kind"], row["key"], row["filter"], row["doc"]),
                                               run_id=run_id))
            site.execute("update webapp.publish_runs set finished_at = now() where run_id = %s", (run_id,))
            moved = site.execute("select count(*) as n from webapp.documents "
                                 "where not (kind = 'page' and key = any(%s))", (list(KEPT),)).fetchone()["n"]
            if moved != sending["documents"]:
                raise PushError(f"Pushed {moved} documents but {sending['documents']} were due. "
                                f"The push was rolled back and the site is unchanged.")
    print(f"\n  Pushed run {source['run_id']} to {target} as site run {run_id}: {moved} documents.")
    return 0
