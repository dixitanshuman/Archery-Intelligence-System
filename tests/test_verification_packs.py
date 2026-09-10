"""Folder names for the per-competition verification packs.

Two things can go wrong silently here and both would only show up as a
half-copied folder on somebody's disk: a name too long for Windows to open, and
two competitions landing in the same folder. Both are pinned.
"""

from __future__ import annotations

from datetime import date

import pytest

from build_verification_packs import STEM_LIMIT, city_of, disagreements, pack_name


def _competition(**overrides) -> dict:
    base = {
        "competition_id": 23,
        "name": "4th NTPC National Ranking Archery Tournament",
        "comp_date": date(2025, 3, 16),
        "venue": "Arni University , Indora, Himachal Pradesh",
    }
    base.update(overrides)
    return base


class TestCityOf:
    @pytest.mark.parametrize("venue, expected", [
        ("Arni University , Indora, Himachal Pradesh", "Indora"),
        ("DDA Yamuna Sports Complex, Surajmal Vihar, Delhi", "Delhi"),
        ("DDA YAMUNA SPORTS COMPLEX, DELHI", "Delhi"),
        ("Army Sports Institute, Pune, Maharashtra", "Pune"),
        ("SAI NCOE Kolkata, West Bengal", "Kolkata"),
        # The same range, typed two ways, a year apart.
        ("Jagatpura Archery Range , Jaipur Rajasthan", "Jaipur"),
        ("JAGATPURA ARCHERY RANGE, JAIPUR, RAJASTHAN", "Jaipur"),
    ])
    def test_reads_the_place_out_of_a_venue(self, venue: str, expected: str) -> None:
        assert city_of(venue) == expected

    def test_falls_back_to_the_part_before_the_state(self) -> None:
        """A venue the gazetteer has never seen still names a folder."""
        assert city_of("Some New Stadium, Bokaro, Jharkhand") == "Bokaro"

    def test_an_empty_venue_is_not_an_error(self) -> None:
        assert city_of(None) == ""
        assert city_of("") == ""


class TestPackName:
    def test_the_name_carries_date_id_competition_and_city(self) -> None:
        name = pack_name(_competition())
        assert name.startswith("2025-03-16 c23 ")
        assert "4th NTPC National Ranking" in name
        assert name.endswith(" - Indora")

    def test_two_competitions_of_the_same_name_get_different_folders(self) -> None:
        """This archive holds two "4th NTPC National Ranking Archery
        Tournament", a year apart. One folder for both would overwrite one."""
        first = pack_name(_competition())
        second = pack_name(_competition(competition_id=26,
                                        comp_date=date(2026, 3, 7),
                                        venue="BBMB Ground, Sundernagar (Mandi), "
                                              "Himachal Pradesh"))
        assert first != second

    @pytest.mark.parametrize("name", [
        "31st NTPC Senior Indian Round, 44th NTPC Senior Recurve and 20th NTPC "
        "senior Compound (M&W) National Archery Championship",
        "Selection Trial for the Junior & Cadet (Recurve & Compound) Archers "
        "for the Asia Cup WRT Stage 2 & World Archery Youth Championship",
    ])
    def test_a_long_competition_name_is_bounded(self, name: str) -> None:
        """The folder name is repeated in both filenames inside it, so the
        limit is what keeps the path under Windows' 260 characters."""
        assert len(pack_name(_competition(name=name))) <= STEM_LIMIT

    def test_the_city_survives_the_truncation(self) -> None:
        """Truncating from the right would cut the city off the end, which is
        the part that says which of two same-named competitions this is."""
        assert pack_name(_competition(name="x" * 300)).endswith(" - Indora")

    def test_illegal_characters_are_removed(self) -> None:
        name = pack_name(_competition(name='4th NTPC "Ranking" / Trial: 2025'))
        assert not set(name) & set('<>:"/\\|?*')


class TestDisagreements:
    def test_silence_when_every_sheet_matches(self) -> None:
        assert disagreements({"Qualification": 259}, {"Qualification": 259}) == []

    def test_a_missing_sheet_counts_as_zero_rows(self) -> None:
        """An absent sheet is fine where the table is empty, and a defect
        where it is not - the pack would look complete and not be."""
        assert disagreements({}, {"Round Robin": 0}) == []
        assert disagreements({}, {"Qualification": 259}) == [
            "Qualification: workbook 0, table 259"]
