"""The podiums read off a page by hand, and the one that was filed under the
wrong event.

``derive_medals.FROM_THE_PAGE`` carried the Vijayawada 2026 Compound Women
**Junior** podium - Sandiya, Kamineni Rishi Keerthana, Banavath Priya
Vaishnavi, printed on page 16 - under **Sub Junior**. Derivation never
overwrites, and the Sub Junior final has no winner recorded, so the one empty
place, gold, went to Sandiya: an event she never shot, and a third gold in the
medal table where she won two. The Sub Junior champion, whom page 19 prints as
"AAI-010778 VEGESNA SPOORTHI Andhra Pradesh 1st", had no placing at all.
"""

from __future__ import annotations

import derive_medals
from apply_printed_placings import read_rules

VIJAYAWADA = "3rd Khelo India National Ranking for Women"
JUNIOR_PODIUM = {
    1: "Sandiya",
    2: "KAMINENI RISHI KEERTHANA",
    3: "BANAVATH PRIYA VAISHNAVI",
}


def test_the_junior_podium_is_filed_under_junior() -> None:
    key = (VIJAYAWADA, "Compound", "Female", "Junior")
    assert derive_medals.FROM_THE_PAGE.get(key) == JUNIOR_PODIUM


def test_no_sub_junior_override_names_the_junior_podium() -> None:
    key = (VIJAYAWADA, "Compound", "Female", "Sub Junior")
    assert key not in derive_medals.FROM_THE_PAGE


def test_the_sub_junior_champion_is_recorded_from_the_page() -> None:
    rules, refused = read_rules()
    assert refused == []
    gold = [r for r in rules
            if "Vijayawada" in r.source_file and r.event_name == "Compound"
            and r.gender == "Female" and r.event_level == "Sub Junior"
            and r.position == 1]
    assert len(gold) == 1
    assert (gold[0].aai_id, gold[0].athlete_name, gold[0].page) == (
        "AAI-010778", "VEGESNA SPOORTHI", 19)
