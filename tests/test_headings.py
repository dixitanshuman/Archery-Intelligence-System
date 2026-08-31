"""Event heading interpretation.

The heading decides four output columns, so a heading read wrongly mislabels
every row beneath it. These cover the two traps the module was written around -
``WOMEN`` containing ``MEN`` and ``SUB-JUNIOR`` containing ``JUNIOR`` - and the
doubled-letter defect found in the 38th National Games document.
"""

from __future__ import annotations

from extractors.archery.headings import (
    EventHeading,
    HeadingIssue,
    SkippedSection,
    looks_like_heading,
    parse_heading,
)


def parsed(text: str) -> EventHeading:
    result = parse_heading(text)
    assert isinstance(result, EventHeading), f"{text!r} gave {result!r}"
    return result


class TestTheContainmentTraps:
    def test_women_is_not_read_as_men(self) -> None:
        assert parsed("RECURVE WOMEN").gender == "Female"

    def test_sub_junior_is_not_read_as_junior(self) -> None:
        heading = parsed("SUB-JUNIOR RECURVE GIRLS")
        assert heading.event_level == "Sub Junior"
        # The distance follows the level, so getting the level wrong would also
        # put these rows at 70m instead of 60m.
        assert heading.event_distance == "60m"


class TestDoubledHeadings:
    """A heading drawn twice to fake bold weight.

    The page looks normal but the text layer holds every letter twice. In the
    38th National Games document this hid ``COMPOUND MEN`` on the page carrying
    45 men's results, and 40 of those rows reached the master filed as Female.
    """

    def test_a_fully_doubled_heading_is_read(self) -> None:
        heading = parsed("CCOOMMPPOOUUNNDD MMEENN")
        assert (heading.gender, heading.event_name) == ("Male", "Compound")

    def test_doubling_does_not_flip_the_gender(self) -> None:
        assert parsed("RREECCUURRVVEE WWOOMMEENN").gender == "Female"

    def test_a_doubled_heading_is_detected_as_one(self) -> None:
        assert looks_like_heading("CCOOMMPPOOUUNNDD MMEENN") is True

    def test_the_level_survives_doubling(self) -> None:
        heading = parsed("SSEENNIIOORR CCOOMMPPOOUUNNDD WWOOMMEENN")
        assert (heading.gender, heading.event_level) == ("Female", "Senior")


class TestUndoublingIsConservative:
    """Collapsing must not damage text that merely looks repetitive."""

    def test_ordinary_headings_are_untouched(self) -> None:
        assert parsed("COMPOUND MEN").event_name == "Compound"
        assert parsed("RECURVE WOMEN").event_name == "Recurve"

    def test_a_medal_table_is_still_not_a_heading(self) -> None:
        """``GG SS BB`` is gold/silver/bronze, not a doubled word."""
        assert looks_like_heading("GG SS BB GG SS BB") is False

    def test_short_paired_tokens_are_left_alone(self) -> None:
        """Two- and four-letter tokens are below the collapse threshold."""
        assert looks_like_heading("AA BB") is False

    def test_team_events_are_still_skipped_not_parsed(self) -> None:
        assert isinstance(parse_heading("COMPOUND WOMEN TEAM"), SkippedSection)

    def test_an_uninterpretable_heading_still_reports_why(self) -> None:
        assert isinstance(parse_heading("COMPOUND"), HeadingIssue)


class TestTeamHeadingsAreRecognised:
    """A team heading names no gender, and must still close the section above it.

    ``looks_like_heading`` originally required a Men/Women/Boys/Girls token, so
    ``RECURVE MIX TEAM`` was not seen as a heading at all. The section above it
    therefore stayed open and the team table was read as a continuation of it -
    in the Khelo India Youth Games document that put 22 mixed team rows, men and
    women together, into COMPOUND GIRLS.

    Recognising the heading does not extract it: it is out of scope, so it
    becomes a SkippedSection, which is what drops the rows.
    """

    def test_mix_team_is_recognised(self) -> None:
        assert looks_like_heading("RECURVE MIX TEAM") is True

    def test_mix_team_is_skipped_not_extracted(self) -> None:
        assert isinstance(parse_heading("RECURVE MIX TEAM"), SkippedSection)

    def test_the_spelled_out_form_works_too(self) -> None:
        assert looks_like_heading("COMPOUND MIXED TEAM") is True
        assert isinstance(parse_heading("COMPOUND MIXED TEAM"), SkippedSection)

    def test_a_gendered_team_heading_still_skips(self) -> None:
        assert looks_like_heading("RECURVE MEN TEAM") is True
        assert isinstance(parse_heading("RECURVE MEN TEAM"), SkippedSection)

    def test_individual_events_are_untouched(self) -> None:
        assert isinstance(parse_heading("RECURVE BOYS"), EventHeading)
        assert isinstance(parse_heading("COMPOUND GIRLS"), EventHeading)

    def test_a_data_row_naming_a_bow_style_is_not_a_heading(self) -> None:
        """The relaxation must not turn athlete rows into headings."""
        assert (
            looks_like_heading("Some archer named Compound Singh from Recurve town")
            is False
        )
