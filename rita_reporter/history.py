"""The international qualification history, read from Postgres.

The report generator wants two sequences of qualification rows, national and
international, and builds each archer's history from them. National still comes
from `Master_Results_National.xlsx`, which is the system of record for it.

International does not, because there is no longer a workbook to read: the
legacy `Master_Results_International.xlsx` was retired when the World Archery
scraper replaced it, and the live archive - 218 competitions, linked to the
roster by AAI id - is in Postgres. This rebuilds the rows the generator expects
directly from that archive.

The shape is the national master's own, column for column, because both are
read by the same code. Only Indians with an `aai_id` appear: an athlete with no
link cannot be matched to a squad member, and including them would put another
nation's scores into a VBF archer's history.
"""

from __future__ import annotations

from database.connection import fetch_all

__all__ = ["international_rows"]

#: The national master's columns, which `analysis.sources.read_sheet` returns
#: and `merge_qualifications` reads. Anything absent here is absent there too.
_SOURCE = "worldarchery (Postgres)"


def international_rows() -> list[dict]:
    """Every linked Indian international qualification result.

    One row per athlete per event, matching the national master's columns so
    the history builder needs no special case for it.
    """
    rows = fetch_all("""
        select c.name          as comp_name,
               c.start_date    as comp_date,
               coalesce(nullif(c.venue, ''), nullif(c.place, ''),
                        c.country, '')            as venue,
               a.aai_id        as aai_id,
               a.name          as name,
               e.gender        as gender,
               e.distance_m    as distance_m,
               e.age_level     as age_level,
               e.bow_style     as bow_style,
               q.score_1       as score_1,
               q.score_2       as score_2,
               q.total         as total
        from wa_qualification q
        join wa_events e       on e.wa_event_id = q.wa_event_id
        join wa_competitions c on c.wa_competition_id = e.wa_competition_id
        join wa_athletes a     on a.wa_athlete_id = q.wa_athlete_id
        where a.aai_id is not null
          and q.total is not null
        order by c.start_date, a.aai_id
    """)

    out: list[dict] = []
    for index, row in enumerate(rows, start=1):
        day = row["comp_date"]
        distance = row["distance_m"]
        out.append({
            "source_file": _SOURCE,
            "source_sha256": "",
            "record_type": "Results",
            "record_index": index,
            "extracted_at": "",
            "run_id": "",
            "min_confidence": 1,
            "Comp_Name": row["comp_name"],
            # The national master writes dd-mm-yyyy and the reader parses that
            # first, so matching it avoids relying on a fallback.
            "Comp_Date": day.strftime("%d-%m-%Y") if day else None,
            "Venue": row["venue"],
            "AAI_ID": row["aai_id"],
            "Name": row["name"],
            "Gender": row["gender"],
            "Event Distance": f"{distance}m" if distance else None,
            "Event Level": row["age_level"],
            "Event Name": row["bow_style"],
            "Round": 1,
            "Score 1": row["score_1"],
            "Score 2": row["score_2"],
            "Total": row["total"],
            "KID": None,
        })
    return out
