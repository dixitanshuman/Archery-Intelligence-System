"""The tough-day index: each field against its own usual level."""

from __future__ import annotations

from datetime import date, timedelta

from webapp_publisher.conditions import BAND_WORDS, band, competition_index, measure, _cuts
from webapp_publisher.facts import Round


def rnd(aai, event, day, score, category="RM70", archive="national", **kw):
    return Round(aai_id=aai, archive=archive, event_id=event, competition_id=event.replace("e", "c"),
                 competition="X", day=day, category=category, filters=("all",), score=score, rounds=1, rank=None, **kw)


D0 = date(2025, 6, 1)


def field(event, day, delta, n=8):
    """n archers, each with two usual scores of 650 elsewhere, shooting 650 + delta here."""
    out = []
    for i in range(n):
        a = f"A{i}" if event == "e1" else f"{event}-A{i}"
        out += [rnd(a, f"{event}-u1", day - timedelta(days=30), 650.0), rnd(a, f"{event}-u2", day + timedelta(days=30), 650.0),
                rnd(a, event, day, 650.0 + delta)]
    return out


def test_an_event_s_index_is_the_median_of_each_archer_against_their_usual():
    c = measure(field("e1", D0, -9.0))
    assert c.events["e1"]["index"] == -9.0 and c.events["e1"]["measured"] == 8
    assert c.usual[("A0", "e1")] == -9.0


def test_an_event_needs_eight_archers_with_a_usual_level():
    c = measure(field("e1", D0, -9.0, n=7))
    assert "e1" not in c.events and c.usual[("A0", "e1")] == -9.0


def test_usual_takes_only_the_same_category_within_a_year_and_counted_scores():
    rows = [rnd("A", "e1", D0, 640.0), rnd("A", "e2", D0 - timedelta(days=100), 650.0),
            rnd("A", "e3", D0 + timedelta(days=200), 660.0), rnd("A", "e4", D0 - timedelta(days=400), 700.0),
            rnd("A", "e5", D0, 700.0, category="RM60"), rnd("A", "e6", D0, 700.0, below_floor=True),
            rnd("A", "w1", D0, 700.0, archive="international")]
    assert measure(rows).usual[("A", "e1")] == -15.0     # 640 against the mean of 650 and 660


def test_bands_come_from_where_an_index_falls_among_all():
    cuts = _cuts([float(v) for v in range(-10, 10)])      # twenty values, -10 .. 9
    assert len(cuts) == 4
    assert [band(v, cuts) for v in (-10.0, -6.0, 0.0, 6.0, 9.0)] == list(BAND_WORDS)
    assert band(None, cuts) is None and band(1.0, []) is None and _cuts([1.0] * 9) == []


def test_a_competition_s_index_is_the_median_of_its_measured_events():
    c = measure(field("e1", D0, -9.0) + field("e2", D0, -3.0) + field("e3", D0, 4.0))
    assert competition_index(c, ["e1", "e2", "e3", "e9"]) == -3.0
    assert competition_index(c, ["e9"]) is None
