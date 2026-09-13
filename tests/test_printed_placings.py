"""The placings a page prints, applied without overwriting or inventing.

Every rule this stage refuses is a way a hand-kept file could otherwise damage
a results sheet that is otherwise correct - measured against the PDFs, the
recorded placings were right in every event checked. Each refusal is pinned.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from apply_printed_placings import RECORD_TYPE, Rule, plan, read_rules

HEAD = ["source_file", "source_sha256", "record_type", "record_index",
        "extracted_at", "run_id", "min_confidence", "Comp_Name", "Comp_Date",
        "Venue", "Phase", "Event Name", "Event Level", "Event Distance",
        "Gender", "Category", "Position", "Athlete Name", "AAI ID", "Medal",
        "Page"]
DOC = "3rd NTPC Khelo India National Ranking, Vijayawada.pdf"


def _row(position: int, name: str, aai: str, *, level: str = "Senior") -> tuple:
    values = dict.fromkeys(HEAD)
    values.update({
        "source_file": DOC, "source_sha256": "abc", "record_type": "Elimination Ranks",
        "min_confidence": 1, "Comp_Name": "3rd Khelo India", "Comp_Date": "21-02-2026",
        "Venue": "Vijayawada", "Phase": "Individual Elimination",
        "Event Name": "Compound", "Event Level": level, "Event Distance": "50m",
        "Gender": "Female", "Category": f"Compound Women {level}",
        "Position": position, "Athlete Name": name, "AAI ID": aai, "Page": 12,
    })
    return tuple(values[h] for h in HEAD)


def _rule(position: int = 13, aai: str = "AAI-6153", name: str = "Reshma Banerjee",
          *, level: str = "Senior", source: str = DOC) -> Rule:
    return Rule(source_file=source, event_name="Compound", gender="Female",
                event_level=level, position=position, aai_id=aai,
                athlete_name=name, page=13, evidence="page 13 prints it")


ROWS = [_row(12, "Someone", "AAI-0001"), _row(14, "Another", "AAI-0002")]


class TestPlan:
    def test_a_free_place_is_added_with_the_event_inherited(self):
        added, _ = plan([_rule()], HEAD, ROWS)
        assert len(added) == 1
        row = dict(zip(HEAD, added[0]))
        assert (row["Position"], row["AAI ID"], row["Page"]) == (13, "AAI-6153", 13)
        assert row["record_type"] == RECORD_TYPE
        # Inherited from the event, so the loader attaches it to the right
        # competition and document.
        assert (row["Comp_Name"], row["source_sha256"], row["Event Distance"]) == (
            "3rd Khelo India", "abc", "50m")

    def test_a_place_below_the_podium_carries_no_medal(self):
        added, _ = plan([_rule()], HEAD, ROWS)
        assert dict(zip(HEAD, added[0]))["Medal"] is None

    def test_a_place_held_by_another_archer_is_never_overwritten(self):
        added, report = plan([_rule(position=12)], HEAD, ROWS)
        assert added == []
        assert any("HELD" in line for line in report)

    def test_an_archer_already_placed_is_not_placed_twice(self):
        added, report = plan([_rule(position=13, aai="AAI-0002")], HEAD, ROWS)
        assert added == []
        assert any("PLACED" in line for line in report)

    def test_running_twice_adds_nothing_the_second_time(self):
        first, _ = plan([_rule()], HEAD, ROWS)
        second, report = plan([_rule()], HEAD, ROWS + [tuple(first[0])])
        assert second == []
        assert any("already there" in line for line in report)

    def test_two_rules_for_one_place_are_both_refused(self):
        """Choosing between contradictory rules would be guessing."""
        rules = [_rule(aai="AAI-6153"), _rule(aai="AAI-9999", name="Someone Else")]
        added, report = plan(rules, HEAD, ROWS)
        assert added == []
        assert sum("CONTRADICTED" in line for line in report) == 2

    def test_one_archer_in_two_rules_is_refused(self):
        added, _ = plan([_rule(position=13), _rule(position=15)], HEAD, ROWS)
        assert added == []

    def test_a_rule_cannot_create_an_event(self):
        """The event's own rows supply its competition and document; a rule
        for an event with none has nothing true to attach to."""
        added, report = plan([_rule(level="Sub Junior")], HEAD, ROWS)
        assert added == []
        assert any("NO EVENT" in line for line in report)

    def test_the_key_is_the_document_not_the_competition_name(self):
        """Two competitions in this archive share a name a year apart."""
        added, _ = plan([_rule(source="4th NTPC, a year later.pdf")], HEAD, ROWS)
        assert added == []

    def test_the_same_place_in_another_event_is_independent(self):
        rows = ROWS + [_row(1, "Sub Junior Winner", "AAI-0003", level="Sub Junior")]
        added, _ = plan([_rule(level="Sub Junior", position=13)], HEAD, rows)
        assert len(added) == 1


class TestReadRules:
    def _write(self, tmp_path: Path, body: str) -> Path:
        path = tmp_path / "rules.csv"
        path.write_text(
            "source_file,event_name,gender,event_level,position,aai_id,"
            "athlete_name,page,evidence\n" + body, encoding="utf-8")
        return path

    def test_a_quoted_filename_with_commas_survives(self, tmp_path):
        """The real filenames carry commas; the key must match them exactly."""
        path = self._write(tmp_path,
                           '"Held at Vijayawada, Andhra Pradesh.pdf",Compound,Female,'
                           'Senior,13,AAI-6153,Reshma Banerjee,13,page 13 prints it\n')
        rules, refused = read_rules(path)
        assert refused == []
        assert rules[0].source_file == "Held at Vijayawada, Andhra Pradesh.pdf"

    def test_a_rule_without_evidence_is_refused(self, tmp_path):
        path = self._write(tmp_path, "doc.pdf,Compound,Female,Senior,13,AAI-6153,"
                                     "Reshma Banerjee,13,\n")
        rules, refused = read_rules(path)
        assert rules == []
        assert "evidence" in refused[0]

    @pytest.mark.parametrize("position", ["0", "17", "thirteenth"])
    def test_a_position_outside_the_order_is_refused(self, tmp_path, position):
        path = self._write(tmp_path, f"doc.pdf,Compound,Female,Senior,{position},"
                                     "AAI-6153,Reshma Banerjee,13,page 13 prints it\n")
        rules, refused = read_rules(path)
        assert rules == [] and len(refused) == 1

    def test_the_committed_rules_all_parse(self):
        """The file in the repository, not a fixture."""
        rules, refused = read_rules()
        assert refused == []
        assert rules and all(r.evidence for r in rules)
