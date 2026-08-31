# Retired code

Superseded, kept because this project is not under version control.

## `scrape_international.py` + `worldarchery_scraper.py`

The first international scraper. It walked a two-year window, took Indian
qualification scores only, and wrote `Master_Results_International.xlsx` —
20 competitions, 312 rows.

Replaced on 2026-08-22 by `scrape_world_archery.py`, which harvests every
outdoor target competition since the 2016 Rio Olympics for every nation:
**218 competitions, 40,511 qualification entries, 56,730 matches, 40,700 final
placings and 3,967,290 arrows.** The old scraper reached none of the
eliminations, none of the final placings and none of the arrows, because it
only ever called `QUAIND`.

Its one lasting contribution was the 101 World Archery player ids an operator
confirmed by hand through `map_player_ids.py`. Those are carried in
`wa_athlete_decisions.csv`, which reproduces all 212 roster links on its own.

`scrapers/worldarchery/api.py` and `categories.py` were **not** retired — the
new harvester and the benchmark pipeline both still use them.
