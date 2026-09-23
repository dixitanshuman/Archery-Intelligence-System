"""The link between the two archives, carried on the durable identifier.

`wa_athletes.aai_id` is what the link *is* (migration 0015). Two notes of it are
kept beside it for convenience, and both are casualties of a national reload:

- `wa_athletes.athlete_id` holds the roster's serial, which ``truncate ...
  restart identity`` reissues on every ``--refresh``. It survives only while
  no archer is added or removed upstream, and nothing reports when it stops.
- `athletes.wa_player_id` is emptied with the rest of the roster.

Neither needs a decision to restore - the decision is `aai_id`, made by
`link_wa_athletes.py` and kept in `wa_athlete_decisions.csv`. So the load
carries both after every refresh, and the linker calls the same function when it
writes new links. It never makes a link; it only copies the ones that exist.
"""

from __future__ import annotations

__all__ = ["carry_wa_links"]


def carry_wa_links(conn) -> tuple[int, int]:
    """Bring both notes of the link into step with `aai_id`.

    Returns ``(repaired, carried)``: stale `wa_athletes.athlete_id` values
    refreshed, and roster rows given their World Archery number. The caller
    owns the transaction.

    **One number per archer, the most recently seen.** World Archery lists a few
    archers twice - Isha Ketan Pawar is 27316 from 2019 and 45109 from 2022 - and
    an update joined to both rows would take whichever the planner met first.
    The latest is the number World Archery is using now.
    """
    with conn.cursor() as cur:
        cur.execute("""
            update wa_athletes w set athlete_id = a.athlete_id
            from athletes a
            where w.aai_id = a.aai_id
              and w.athlete_id is distinct from a.athlete_id
        """)
        repaired = cur.rowcount
        cur.execute("""
            update athletes a set wa_player_id = w.wa_athlete_id
            from (
                select distinct on (aai_id) aai_id, wa_athlete_id
                  from wa_athletes
                 where aai_id is not null
                 order by aai_id, last_seen desc nulls last, wa_athlete_id desc
            ) w
            where w.aai_id = a.aai_id
              and a.wa_player_id is distinct from w.wa_athlete_id
        """)
        carried = cur.rowcount
    return repaired, carried
