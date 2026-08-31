"""Empty the derived tables so a load rebuilds them from the workbooks.

The loader is deliberately additive - every write is an upsert or an
``on conflict do nothing``, keyed on a natural key - so re-running it can add
and correct rows but can never remove one. That is the right behaviour for a
loader and the wrong behaviour after a *deletion*: the 272 elimination matches
and 84 misread qualification rows deleted from the workbooks on 2026-08-21 stay
in Postgres forever, and every count computed from the database is wrong by
exactly the rows the operator asked to be rid of.

So the tables are emptied and reloaded rather than merged into. Everything in
them is derived from the workbooks and the migrations, so nothing is lost that
cannot be rebuilt - which is the whole reason this is safe to do.

What is **not** touched:

``schema_migrations``, because the schema itself is not being rebuilt - the
tables, views, constraints and the database all survive. This empties data, it
does not drop anything.

    python reset_database.py --dry-run     list what would be emptied
    python reset_database.py               empty it
    python build_database.py --load        then reload from the workbooks
"""

from __future__ import annotations

import argparse
import sys

import psycopg
from psycopg import sql

from database.settings import DatabaseSettings

#: Tables the *migrations* fill, not the loader. Emptying these would not be
#: undone by a reload - the loader never inserts into them - so the schema
#: would come back up with no age levels, no competition types and no round
#: names, and every foreign key pointing at them would fail. Verified against
#: ``db/migrations``: 0001 seeds the first three, 0003 seeds the fourth.
#:
#: ``schema_migrations`` is here for the opposite reason: emptying it would
#: make the schema look unmigrated and the next run would replay every
#: migration over tables that already exist.
KEEP = frozenset({
    "schema_migrations",
    "age_levels",
    "competition_types",
    "elimination_rounds",
    "benchmark_categories",
})

#: Tables filled by a *different pipeline* from a different source. The
#: international results come from the World Archery harvest cache by way of
#: `database.international`, and the national reload does not put them back.
#:
#: Emptying them here was silent and expensive: a routine `--refresh` of the
#: national masters wiped 1.06 million elimination arrows and every
#: international result with them, and the load that followed reported success
#: because it had never been asked to load them in the first place.
#:
#: Matched by prefix rather than listed, so a table added to that schema later
#: is protected without anyone having to remember this file exists.
KEEP_PREFIXES = ("wa_",)


def _protected(name: str) -> bool:
    """Whether a table must survive a reload of the national masters."""
    return name in KEEP or name.startswith(KEEP_PREFIXES)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    settings = DatabaseSettings.load()
    with psycopg.connect(settings.database_url) as conn:
        tables = [
            name for (name,) in conn.execute(
                "select tablename from pg_tables where schemaname = 'public' "
                "order by tablename"
            ).fetchall()
            if not _protected(name)
        ]
        if not tables:
            print("no data tables found")
            return 0

        print(f"{len(tables)} table(s) to empty:\n")
        for name in tables:
            count = conn.execute(
                sql.SQL("select count(*) from {}").format(sql.Identifier(name))
            ).fetchone()[0]
            print(f"   {name:34} {count:>9,} row(s)")

        kept = sorted(KEEP) + [f"{prefix}* (international)"
                               for prefix in KEEP_PREFIXES]
        print(f"\n   keeping: {', '.join(kept)}")

        if args.dry_run:
            print("\n--dry-run: nothing emptied")
            return 0

        # One statement, so foreign keys never see a half-empty schema.
        conn.execute(
            sql.SQL("truncate {} restart identity cascade").format(
                sql.SQL(", ").join(sql.Identifier(t) for t in tables)
            )
        )
        conn.commit()
        print(f"\nemptied {len(tables)} table(s)")
        print("now run: python build_database.py --load")
    return 0


if __name__ == "__main__":
    sys.exit(main())
