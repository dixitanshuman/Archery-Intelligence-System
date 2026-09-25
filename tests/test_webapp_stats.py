"""Headline numbers: what counts, what needs a minimum, and what each filter sees."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.stats import by_filter, headline, window_start

TODAY = date(2026, 9, 23)
NRT = ("all", "national", "nrt")
WC = ("all", "international", "world_cup")


def rnd(day, score, filters=NRT, **kw):
    return Round(aai_id="A", archive="national", event_id=f"n:{day}", competition_id=f"n:{day}",
                 competition=f"C {day}", day=date.fromisoformat(day), category="RM70",
                 filters=filters, score=score, rounds=1, rank=None, **kw)


def match(won, *, points=None, arrows=None, walkover=False, shoot_off=False, filters=NRT):
    return Match(aai_id="A", archive="national", competition_id="n:1", day=TODAY,
                 category="RM70", filters=filters, round="1/8", won=won, shoot_off=shoot_off,
                 walkover=walkover, points=points, arrows=arrows)


def test_best_scores_recent_average_and_arrow_average():
    rounds = [rnd("2024-10-01", 695.0), rnd("2025-10-27", 677.0), rnd("2026-01-25", 688.0),
              rnd("2026-03-07", 677.0), rnd("2026-05-15", 682.0)]
    block = headline(rounds, [], [], today=TODAY)
    assert block["competitions"] == 5
    assert block["best_all"] == {"score": 695.0, "day": "2024-10-01", "competition": "C 2024-10-01"}
    assert block["best_12m"]["score"] == 688.0
    assert block["recent_avg"] == {"value": 681.0, "n": 4}
    assert block["qual_arrow_avg"] == {"value": round((677 + 688 + 677 + 682) / 4 / 72, 2), "rounds": 4}


def test_rounds_that_do_not_count_are_ignored():
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-06-01", 350.0, below_floor=True),
              rnd("2026-07-01", None, single_distance=True, first_distance=331)]
    block = headline(rounds, [], [], today=TODAY)
    assert block["competitions"] == 1 and block["best_all"]["score"] == 682.0


def test_nothing_to_show_is_none_not_zero():
    block = headline([], [], [], today=TODAY)
    assert block["best_all"] is None and block["recent_avg"] is None
    assert block["qual_arrow_avg"] is None and block["elimination"] is None
    assert block["round_robin"] is None and block["form_line"] == [] and block["competitions"] == 0


def test_win_percentage_needs_six_matches_and_skips_walkovers():
    five = [match(True)] * 4 + [match(False)] + [match(True, walkover=True)]
    e = headline([], five, [], today=TODAY)["elimination"]
    assert (e["matches"], e["wins"], e["losses"], e["win_pct"]) == (5, 4, 1, None)
    six = five + [match(True)]
    assert headline([], six, [], today=TODAY)["elimination"]["win_pct"] == 83.3


def test_elimination_arrow_average_and_set_point_matches():
    ms = [match(True, points=147.0, arrows=15), match(False, points=141.0, arrows=15),
          match(True, shoot_off=True)]
    e = headline([], ms, [], today=TODAY)["elimination"]
    assert e["arrow_avg"] == {"value": round(288 / 30, 2), "arrows": 30}
    assert e["set_points_only"] == 1 and e["shoot_offs"] == 1 and e["shoot_off_wins"] == 1


def test_round_robin_block():
    rr = [RoundRobinMatch("A", "n:6", TODAY, "RM70", NRT, True, 144, 15)] * 6
    block = headline([], [], rr, today=TODAY)["round_robin"]
    assert block == {"matches": 6, "wins": 6, "losses": 0, "win_pct": 100.0,
                     "arrow_avg": {"value": 9.6, "arrows": 90}}


def test_form_line_is_the_mean_of_the_latest_four_at_each_point():
    rounds = [rnd(f"2026-0{m}-01", s) for m, s in [(1, 670.0), (2, 674.0), (3, 678.0), (4, 682.0), (5, 686.0)]]
    line = headline(rounds, [], [], today=TODAY)["form_line"]
    assert line == [{"day": "2026-04-01", "value": 676.0}, {"day": "2026-05-01", "value": 680.0}]


def test_each_filter_sees_only_its_own_results():
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-07-07", 691.0, filters=WC)]
    blocks = by_filter(rounds, [], [], today=TODAY,
                       filters=["all", "national", "nrt", "international", "world_cup"])
    assert blocks["all"]["best_all"]["score"] == 691.0
    assert blocks["nrt"]["best_all"]["score"] == 682.0
    assert blocks["world_cup"]["competitions"] == 1


def gapped(day, leader, top8, filters=NRT):
    return rnd(day, 680.0, filters, gap_leader=leader, gap_top8=top8)


def test_the_gap_block_takes_medians_over_two_years():
    rounds = [gapped("2024-09-01", -30.0, -20.0),      # before the window (2024-09-23)
              gapped("2025-01-10", -9.0, -1.5), gapped("2025-06-12", 0.0, 2.0),
              gapped("2026-01-25", 4.0, 10.0), gapped("2026-05-15", -3.0, -0.4),
              rnd("2026-06-01", 681.0)]                  # no field of 8: no gap
    assert headline(rounds, [], [], today=TODAY)["gap"] == {"leader": -1.5, "top8": 0.8, "led": 2, "n": 4}


def test_below_three_competitions_the_gap_shows_its_count_but_no_median():
    rounds = [gapped("2026-01-25", 4.0, 10.0), gapped("2026-05-15", -3.0, -0.4)]
    assert headline(rounds, [], [], today=TODAY)["gap"] == {"leader": None, "top8": None, "led": 1, "n": 2}


def test_no_gap_at_all_is_none():
    assert headline([rnd("2026-05-15", 682.0)], [], [], today=TODAY)["gap"] is None


def test_the_gap_follows_the_filter():
    rounds = [gapped("2025-06-12", 0.0, 2.0), gapped("2026-01-25", 4.0, 10.0),
              gapped("2026-05-15", -3.0, -0.4), gapped("2026-07-07", -12.0, -6.0, filters=WC)]
    blocks = by_filter(rounds, [], [], today=TODAY, filters=["all", "nrt", "world_cup"])
    assert blocks["nrt"]["gap"]["n"] == 3 and blocks["all"]["gap"]["n"] == 4
    assert blocks["world_cup"]["gap"] == {"leader": None, "top8": None, "led": 0, "n": 1}


def test_the_window_starts_the_same_day_two_years_back():
    assert window_start(date(2026, 9, 23)) == date(2024, 9, 23)
    assert window_start(date(2028, 2, 29)) == date(2026, 2, 28)
