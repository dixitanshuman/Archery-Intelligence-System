"""Reading the full final ranking a document prints after its brackets.

The geometry here is copied from the 46th NTPC Junior National (Jaipur,
October 2026), pages 22, 50 and 56, as the PDF loader reads them. Before this
the reader skipped those pages and the event kept only its top three.
"""

from __future__ import annotations

from pathlib import Path

from extractors.archery.elimination.bracket import Placing
from extractors.archery.elimination.rank_list import (
    find_rank_list_header,
    read_rank_list,
)
from extractors.archery.elimination.reader import (
    CategoryBracket,
    _apply_rank_list,
    read_eliminations,
)
from extractors.archery.headings import parse_heading
from extractors.archery.layout import group_lines
from extractors.loaders.base import LoadedDocument, PageContent, Word


def _line(top: float, *words: tuple[float, float, str], page: int = 22) -> list[Word]:
    return [Word(text=t, x0=a, x1=b, top=top, bottom=top + 8, page=page) for a, b, t in words]


def _name(x: float, text: str) -> list[tuple[float, float, str]]:
    """Words of a name laid out from *x*, about 5pt a character."""
    out = []
    for part in text.split():
        width = len(part) * 5.0
        out.append((x, x + width, part))
        x += width + 2.5
    return out


def _row(top: float, rank: str, name: str, state: str, *, page: int = 22,
         rank_x: float = 141.5, name_x: float = 193.3, state_x: float = 365.9) -> list[Word]:
    return _line(top, (rank_x, rank_x + 11.5, rank), *_name(name_x, name),
                 *_name(state_x, state), page=page)


TITLE = _line(98.5, (59.4, 70.0, "46th"), (72.0, 90.0, "NTPC"), (92.0, 120.0, "Junior"),
              (122.0, 160.0, "National"))
EVENT = _line(174.2, (237.1, 270.0, "RECURVE"), (272.0, 313.2, "MEN"))
HEADER = _line(201.8, (134.7, 159.8, "Rank"), (193.5, 220.9, "Name"),
               (366.1, 416.0, "State/Unit"))

PAGE_22_ROWS = [
    ("1", "Goldi Mishra", "Jharkhand"),
    ("2", "Devraj Mohaptra", "Meghalaya"),
    ("3", "Amanat Singh", "Haryana"),
    ("4", "Kantariya Abhaybhai Jagadishbhai", "Gujarat"),
    ("8", "Rairooth Saimourya", "Andhra Pradesh"),
    ("17", "Leishangthem Yuhenba Meetei", "Manipur"),
    ("17", "Aditya Wadhwa", "RSPB"),
    ("17", "Dhruv", "Chandigarh"),
]


def _page_22() -> list[Word]:
    words = TITLE + EVENT + HEADER
    for i, (rank, name, state) in enumerate(PAGE_22_ROWS):
        words += _row(215.0 + 13.2 * i, rank, name, state)
    return words


def test_the_rank_list_header_is_found_with_its_columns():
    header = find_rank_list_header(group_lines(_page_22()))
    assert header is not None
    assert header.name_x0 == 193.5
    assert header.state_x0 == 366.1


def test_every_row_is_read_including_shared_places():
    lines = group_lines(_page_22())
    placings = read_rank_list(lines, find_rank_list_header(lines))
    assert [(p.position, p.name) for p in placings] == [
        (int(r), n) for r, n, _ in PAGE_22_ROWS
    ]
    assert all(p.page == 22 for p in placings)


def test_a_qualification_list_is_not_a_rank_list():
    header = _line(201.8, (134.7, 159.8, "Rank"), (193.5, 220.9, "Name"),
                   (366.1, 416.0, "State/Unit"), (430.0, 445.0, "70m"),
                   (450.0, 465.0, "70m"), (470.0, 490.0, "Total"))
    row = _line(215.0, (144.4, 150.2, "1"), (193.3, 220.0, "Goldi"), (222.0, 250.0, "Mishra"),
                (365.9, 412.3, "Jharkhand"), (430.0, 445.0, "330"), (450.0, 465.0, "331"),
                (470.0, 490.0, "661"))
    assert find_rank_list_header(group_lines(EVENT + header + row)) is None


def test_a_number_on_the_state_side_refuses_the_row():
    words = EVENT + HEADER + _line(215.0, (144.4, 150.2, "1"), (193.3, 220.0, "Goldi"),
                                   (365.9, 412.3, "Jharkhand"), (420.0, 430.0, "661"))
    lines = group_lines(words)
    assert read_rank_list(lines, find_rank_list_header(lines)) == []


def test_a_name_and_state_fused_into_one_word_are_split():
    # Page 50, y=411.2: "SharmaManipur" is one word across the State column.
    header = _line(160.6, (136.0, 162.4, "Rank"), (197.9, 226.9, "Name"),
                   (355.9, 408.6, "State/Unit"), page=50)
    row = _line(411.2, (142.7, 155.7, "17"), (197.8, 274.0, "Kongbrailatpam"),
                (276.5, 318.0, "Punanda"), (320.4, 396.2, "SharmaManipur"), page=50)
    lines = group_lines(header + row)
    [placing] = read_rank_list(lines, find_rank_list_header(lines))
    assert placing.position == 17
    assert placing.name == "Kongbrailatpam Punanda Sharma"


def test_a_name_running_past_the_state_edge_keeps_its_last_word():
    # Page 56, y=341.6: "Shivanand" ends at 359.5, past the column at 355.8.
    header = _line(160.6, (136.0, 162.4, "Rank"), (197.9, 226.9, "Name"),
                   (355.9, 408.6, "State/Unit"), page=56)
    row = _line(341.6, (142.7, 155.7, "33"), (197.8, 250.6, "Bhanushali"),
                (253.1, 307.7, "Dhruptiben"), (310.0, 359.5, "Shivanand"),
                (355.8, 390.5, "Gujarat"), page=56)
    lines = group_lines(header + row)
    [placing] = read_rank_list(lines, find_rank_list_header(lines))
    assert placing.name == "Bhanushali Dhruptiben Shivanand"


def test_the_rank_list_replaces_the_bracket_column_and_keeps_its_ids():
    heading = parse_heading("JUNIOR RECURVE MEN")
    bracket = CategoryBracket(label="x", heading=heading, placings=[
        Placing(1, "Goldi Mishra", "AAI-010001", 21),
        Placing(2, "Devraj Mohaptra", "", 21),
        Placing(3, "Amanat Singh", "AAI-010003", 21),
    ])
    printed = [Placing(int(r), n, "", 22) for r, n, _ in PAGE_22_ROWS]
    _apply_rank_list(bracket, printed)
    assert len(bracket.placings) == len(PAGE_22_ROWS)
    by_name = {p.name: p for p in bracket.placings}
    assert by_name["Goldi Mishra"].aai_id == "AAI-010001"
    assert by_name["Amanat Singh"].aai_id == "AAI-010003"
    assert by_name["Dhruv"].position == 17


def test_the_reader_files_the_rank_list_under_its_event(tmp_path: Path):
    words = _page_22()
    document = LoadedDocument(
        path=tmp_path / "junior.pdf",
        display_name="46th NTPC Junior National Archery Championship Jaipur 2026",
        media_type="application/pdf",
        pages=[PageContent(number=22, text="")],
        _word_supplier=lambda page: words if page == 22 else [],
    )
    data = read_eliminations(document)
    assert len(data.categories) == 1
    [bracket] = data.categories.values()
    assert bracket.label == "Recurve Men Junior"
    assert len(bracket.placings) == len(PAGE_22_ROWS)
    assert 22 in data.pages_read
