"""Does a section's heading agree with the archers printed under it?

The defect this guards against is real and cost 36 rows. One document heads its
sub-junior girls' ranking page ``Ranking - Sub Junior Recurve Boys`` - the same
words as the boys' page before it - so the extractor continued the open section
instead of starting a new one, and 36 girls' results were written as Male.

Two mistakes were made while building the check, and both are pinned here:

* the roster groups archers as ``Men``/``Women`` while a heading is read as
  ``Male``/``Female``, so comparing the two directly made *every* section look
  wrong and stopped correct documents;
* the count and the gender beside it must describe the same rows - reporting the
  majority printed "36 are Male" about 36 rows that were Female.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from extractors.archery.extractor import (
    ArcheryResultsExtractor,
    _as_output_gender,
    _parse_gender_answer,
    _Section,
)
from extractors.archery.headings import FEMALE, MALE, parse_heading
from extractors.archery.rows import AthleteRow, ScoreGroup


def row(aai_id: str, name: str = "Someone") -> AthleteRow:
    return AthleteRow(
        aai_id=aai_id,
        name=name,
        groups=(ScoreGroup(score_1=300, score_2=300),),
        page=1,
        raw=f"1 {aai_id} {name} 300 300 600 1",
    )


def section(heading_text: str, ids: list[str]) -> _Section:
    heading = parse_heading(heading_text)
    return _Section(heading=heading, page=1, rows=[row(i) for i in ids])


def extractor_with(genders: dict[str, str]) -> ArcheryResultsExtractor:
    """An extractor whose roster is *genders*, bypassing the workbook read."""
    made = ArcheryResultsExtractor()
    made._gender_by_id = genders  # noqa: SLF001 - the seam this check hangs on
    return made


class FakeDocument:
    display_name = "test.pdf"
    sha256 = "0" * 64


def questions(ext: ArcheryResultsExtractor, sections: list[_Section], answers=None):
    return ext._resolve_genders(sections, FakeDocument(), answers or {})  # noqa: SLF001


class TestVocabulary:
    """The bug that stopped correct documents."""

    def test_roster_men_maps_to_male(self) -> None:
        assert _as_output_gender("Men") == MALE

    def test_roster_women_maps_to_female(self) -> None:
        assert _as_output_gender("Women") == FEMALE

    def test_a_sound_mens_section_asks_nothing(self) -> None:
        """Every archer agrees; the differing vocabulary must not look like a clash."""
        ext = extractor_with({f"AAI-{n}": "Men" for n in range(20)})
        found = questions(ext, [section("RECURVE MEN", [f"AAI-{n}" for n in range(20)])])
        assert found == []

    def test_a_sound_womens_section_asks_nothing(self) -> None:
        ext = extractor_with({f"AAI-{n}": "Women" for n in range(20)})
        found = questions(
            ext, [section("RECURVE WOMEN", [f"AAI-{n}" for n in range(20)])]
        )
        assert found == []


class TestDetection:
    def test_a_wholly_mislabelled_table_is_caught(self) -> None:
        ext = extractor_with({f"AAI-{n}": "Women" for n in range(20)})
        found = questions(ext, [section("RECURVE MEN", [f"AAI-{n}" for n in range(20)])])
        assert len(found) == 1
        assert found[0].field == "Gender"

    def test_two_tables_merged_into_one_section_are_caught(self) -> None:
        """The real case: 56 boys then 36 girls under one repeated heading."""
        genders = {f"AAI-M{n}": "Men" for n in range(56)}
        genders.update({f"AAI-F{n}": "Women" for n in range(36)})
        ext = extractor_with(genders)
        found = questions(ext, [section("RECURVE BOYS", list(genders))])
        assert len(found) == 1

    def test_the_question_names_the_disagreeing_gender(self) -> None:
        genders = {f"AAI-M{n}": "Men" for n in range(56)}
        genders.update({f"AAI-F{n}": "Women" for n in range(36)})
        ext = extractor_with(genders)
        found = questions(ext, [section("RECURVE BOYS", list(genders))])
        assert "36 are Female" in found[0].description
        assert "36 are Male" not in found[0].description

    def test_one_stale_profile_does_not_stop_a_document(self) -> None:
        """A single archer the roster has wrong is 1 in 161, not a mislabelled table."""
        genders = {f"AAI-{n}": "Men" for n in range(160)}
        genders["AAI-odd"] = "Women"
        ext = extractor_with(genders)
        found = questions(ext, [section("RECURVE MEN", list(genders))])
        assert found == []

    def test_a_thin_table_is_not_judged(self) -> None:
        """Below the minimum, no verdict is offered either way."""
        ext = extractor_with({"AAI-1": "Women", "AAI-2": "Women"})
        found = questions(ext, [section("RECURVE MEN", ["AAI-1", "AAI-2"])])
        assert found == []

    def test_ids_the_roster_does_not_know_are_neither_side(self) -> None:
        ext = extractor_with({})
        found = questions(
            ext, [section("RECURVE MEN", [f"AAI-{n}" for n in range(20)])]
        )
        assert found == []

    def test_no_roster_means_no_check(self) -> None:
        """A deployment with no roster keeps working, it just cannot check."""
        made = ArcheryResultsExtractor()
        assert made._roster_genders() == {}  # noqa: SLF001


class TestAnswers:
    def test_an_answer_regenders_the_heading_instead_of_asking(self) -> None:
        genders = {f"AAI-{n}": "Women" for n in range(20)}
        ext = extractor_with(genders)
        one = section("RECURVE MEN", list(genders))
        ambiguity = questions(ext, [one])[0]

        answered = {ambiguity.to_request(FakeDocument()).key: "Girls"}
        again = questions(ext, [one], answered)

        assert again == []
        assert one.heading.gender == FEMALE

    def test_the_level_and_distance_survive_the_answer(self) -> None:
        genders = {f"AAI-{n}": "Women" for n in range(20)}
        ext = extractor_with(genders)
        one = section("Ranking - Sub Junior Recurve Boys", list(genders))
        ambiguity = questions(ext, [one])[0]

        questions(ext, [one], {ambiguity.to_request(FakeDocument()).key: "Female"})

        assert one.heading.event_level == "Sub Junior"
        assert one.heading.event_distance == "60m"

    @pytest.mark.parametrize(
        "answer,expected",
        [
            ("Male", MALE), ("male", MALE), ("Men", MALE), ("boys", MALE), ("M", MALE),
            ("Female", FEMALE), ("women", FEMALE), ("Girls", FEMALE), ("f", FEMALE),
        ],
    )
    def test_the_words_a_coach_would_type_are_accepted(
        self, answer: str, expected: str
    ) -> None:
        assert _parse_gender_answer(answer) == expected

    @pytest.mark.parametrize("answer", ["", "   ", "yes", "either", "unknown", "1"])
    def test_an_unrecognised_answer_asks_again(self, answer: str) -> None:
        """Never guess from an answer that was not understood."""
        assert _parse_gender_answer(answer) is None
