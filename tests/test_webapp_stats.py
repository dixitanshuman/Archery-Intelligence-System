"""Headline numbers: what counts, what needs a minimum, and what each filter sees."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.stats import (abroad, arrow_average, by_filter, consistency, conversion, h2h_arrow_average, headline,
                                    match_play, match_record, trend, window_start, yearly)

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


def test_headline_and_arrow_average_share_one_window(monkeypatch):
    """best_12m, the headline's qualification arrow average and arrow_average() all look back ARROW_AVERAGE_DAYS: one constant."""
    from webapp_publisher import stats
    rounds = [rnd("2026-03-07", 677.0), rnd("2026-08-01", 648.0)]          # 200 days and 53 days before TODAY
    monkeypatch.setattr(stats, "ARROW_AVERAGE_DAYS", 100)
    block = headline(rounds, [], [], today=TODAY)
    assert block["best_12m"]["score"] == 648.0                              # the 200-day-old round is outside a 100-day window
    assert block["qual_arrow_avg"] == {"value": 9.0, "rounds": 1}
    assert arrow_average(rounds, [], [], today=TODAY, bow="compound")["value"] == 9.0
    monkeypatch.setattr(stats, "ARROW_AVERAGE_DAYS", 300)
    assert headline(rounds, [], [], today=TODAY)["best_12m"]["score"] == 677.0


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


def rrm(won, *, score=None, arrows=None, filters=NRT):
    return RoundRobinMatch("A", "n:6", TODAY, "RM70", filters, won, score, arrows)


def test_match_record_pools_matches_played_and_matches_decided():
    # Elimination: 3 won, 1 lost, plus a walkover that is not played. Round robin: 2 won, 1 lost,
    # plus one undecided. Neither source reaches the six-match minimum alone (4 and 3).
    ms = [match(True)] * 3 + [match(False), match(True, walkover=True)]
    rr = [rrm(True)] * 2 + [rrm(False), rrm(None)]
    assert match_record(ms, rr) == {"matches": 7, "wins": 5, "losses": 2, "win_pct": 71.4}
    block = headline([], ms, rr, today=TODAY)
    assert block["match_record"] == {"matches": 7, "wins": 5, "losses": 2, "win_pct": 71.4}
    # the separate blocks are untouched, and still withhold their own percentage
    assert (block["elimination"]["matches"], block["elimination"]["win_pct"]) == (4, None)
    assert (block["round_robin"]["matches"], block["round_robin"]["win_pct"]) == (3, None)


def test_match_record_applies_the_minimum_to_the_combined_count():
    ms = [match(True)] * 3
    assert match_record(ms, [rrm(True)] * 2)["win_pct"] is None          # 5 matches
    assert match_record(ms, [rrm(True)] * 3)["win_pct"] == 100.0         # 6 matches
    assert match_record([], [rrm(True)] * 6)["win_pct"] == 100.0         # round robin alone counts


def test_match_record_is_none_without_a_match_and_follows_the_filter():
    assert match_record([], []) is None and match_record([match(True, walkover=True)], [rrm(None)]) is None
    wc = ("all", "international", "world_cup")
    blocks = by_filter([], [match(True)] * 6, [rrm(False, filters=wc)] * 6, today=TODAY, filters=["all", "nrt", "world_cup"])
    assert blocks["all"]["match_record"]["matches"] == 12
    assert (blocks["nrt"]["match_record"]["matches"], blocks["nrt"]["match_record"]["win_pct"]) == (6, 100.0)
    assert (blocks["world_cup"]["match_record"]["matches"], blocks["world_cup"]["match_record"]["win_pct"]) == (6, 0.0)


def shot(day, points, arrows, *, category="CM50", walkover=False):
    return Match(aai_id="A", archive="national", competition_id="n:1", day=date.fromisoformat(day), category=category,
                 filters=NRT, round="R16", won=True, shoot_off=False, walkover=walkover, points=points, arrows=arrows)


def robin(day, score, arrows):
    return RoundRobinMatch("A", "n:6", date.fromisoformat(day), "CM50", NRT, True, score, arrows)


MIXED = dict(rounds=[rnd("2026-03-07", 648.0), rnd("2026-05-15", 684.0)],       # 9.0 and 9.5 per arrow, 72 arrows each
             matches=[shot("2026-06-01", 147.0, 15)],                           # 9.8
             rr=[robin("2026-06-02", 144, 15)])                                 # 9.6


def test_arrow_average_sums_points_and_arrows_and_divides_once():
    # 1623 points over 174 arrows. The mean of the four averages would be 9.475.
    block = arrow_average(**MIXED, today=TODAY, bow="compound")
    assert block["value"] == 9.33 and block["arrows"] == 174
    assert (block["rounds"], block["round_robin_matches"], block["elimination_matches"]) == (2, 1, 1)


def test_a_two_arrow_shoot_off_does_not_weigh_as_much_as_a_qualification_round():
    # 648 + 20 points over 72 + 2 arrows is 9.03; averaging the two averages (9.0 and 10.0) would give 9.5.
    block = arrow_average([rnd("2026-03-07", 648.0)], [shot("2026-06-01", 20.0, 2)], [], today=TODAY, bow="compound")
    assert block == {"value": 9.03, "arrows": 74, "rounds": 1, "round_robin_matches": 0,
                     "elimination_matches": 1, "elimination_included": True}


def test_recurve_elimination_is_left_out_and_compound_elimination_is_kept():
    compound = arrow_average(**MIXED, today=TODAY, bow="compound")
    recurve = arrow_average(**MIXED, today=TODAY, bow="recurve")
    assert (compound["value"], compound["elimination_matches"], compound["elimination_included"]) == (9.33, 1, True)
    # 1476 points over 159 arrows: qualification and round robin only
    assert (recurve["value"], recurve["arrows"], recurve["elimination_matches"], recurve["elimination_included"]) == (
        9.28, 159, 0, False)
    assert arrow_average(**MIXED, today=TODAY, bow=None) == recurve         # an unknown bow does not guess


def test_arrow_average_looks_back_365_days_and_counts_only_what_can_count():
    old = dict(rounds=[rnd("2025-09-23", 700.0)], matches=[shot("2025-09-01", 150.0, 15)], rr=[robin("2025-09-01", 150, 15)])
    assert arrow_average(**old, today=TODAY, bow="compound") is None       # 365 days back is outside, as best_12m has it
    edge = arrow_average([rnd("2025-09-24", 648.0)], [], [], today=TODAY, bow="compound")
    assert edge["value"] == 9.0
    junk = arrow_average([rnd("2026-05-01", 350.0, below_floor=True), rnd("2026-05-02", None, single_distance=True)],
                         [shot("2026-05-03", None, None), shot("2026-05-04", 150.0, 15, walkover=True), shot("2026-05-05", 150.0, 0)],
                         [robin("2026-05-06", None, None)], today=TODAY, bow="compound")
    assert junk is None                                                     # set points only, walkovers, no arrows: nothing


def test_arrow_average_is_in_the_headline_per_filter_and_the_qualification_figure_is_unchanged():
    wc = ("all", "international", "world_cup")
    rounds = [rnd("2026-03-07", 648.0), rnd("2026-05-15", 684.0, filters=wc)]
    ms = [shot("2026-06-01", 147.0, 15), shot("2026-06-02", 140.0, 15)]
    blocks = by_filter(rounds, ms, [], today=TODAY, filters=["all", "nrt", "world_cup"], bow="compound")
    assert blocks["all"]["arrow_avg_12m"]["arrows"] == 144 + 30
    assert blocks["nrt"]["arrow_avg_12m"]["arrows"] == 72 + 30 and blocks["world_cup"]["arrow_avg_12m"]["arrows"] == 72
    assert blocks["all"]["qual_arrow_avg"] == {"value": round((648 + 684) / 2 / 72, 2), "rounds": 2}
    recurve = by_filter(rounds, ms, [], today=TODAY, filters=["all"], bow="recurve")["all"]
    assert recurve["arrow_avg_12m"]["arrows"] == 144 and recurve["qual_arrow_avg"] == blocks["all"]["qual_arrow_avg"]
    assert headline([], [], [], today=TODAY)["arrow_avg_12m"] is None


def test_yearly_lists_every_year_with_rounds_its_count_and_the_change_on_the_previous_year():
    rounds = [rnd("2023-03-01", 660.0), rnd("2023-09-01", 670.0), rnd("2025-02-01", 680.0),
              rnd("2025-05-01", 690.0), rnd("2025-08-01", 700.0), rnd("2026-04-01", 685.5)]
    assert yearly(rounds) == [
        {"year": 2023, "mean": 665.0, "rounds": 2, "change": None, "since": None},
        {"year": 2025, "mean": 690.0, "rounds": 3, "change": 25.0, "since": 2023},       # 2024 had no round: the gap is named
        {"year": 2026, "mean": 685.5, "rounds": 1, "change": -4.5, "since": 2025}]       # a single round is listed, not hidden
    assert headline(rounds, [], [], today=TODAY)["yearly"] == yearly(rounds)


def test_yearly_counts_only_counted_rounds_and_is_empty_without_any():
    mixed = [rnd("2025-05-01", 680.0), rnd("2025-06-01", 350.0, below_floor=True),
             rnd("2025-07-01", None, single_distance=True, first_distance=331), rnd("2026-05-01", 690.0)]
    assert [(y["year"], y["rounds"], y["mean"]) for y in headline(mixed, [], [], today=TODAY)["yearly"]] == [
        (2025, 1, 680.0), (2026, 1, 690.0)]
    assert headline([], [], [], today=TODAY)["yearly"] == []
    nrt, wc = ("all", "national", "nrt"), ("all", "international", "world_cup")
    blocks = by_filter([rnd("2025-05-01", 680.0, nrt), rnd("2026-05-01", 690.0, wc)], [], [], today=TODAY, filters=["all", "nrt"])
    assert len(blocks["all"]["yearly"]) == 2 and [y["year"] for y in blocks["nrt"]["yearly"]] == [2025]


def test_the_existing_trend_field_is_untouched_by_the_yearly_one():
    six = [rnd(d, s) for d, s in SIX]
    assert headline(six, [], [], today=TODAY)["trend"] == trend(six) and "yearly" in headline(six, [], [], today=TODAY)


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


def bout(won, rnd="R16", *, sf=None, sa=None, sets=True, opp=None, opp_id=None, noc=None,
         archive="national", filters=NRT, walkover=False):
    return Match(aai_id="A", archive=archive, competition_id="n:1", day=TODAY, category="RM70",
                 filters=filters, round=rnd, won=won, shoot_off=False, walkover=walkover,
                 points=None, arrows=None, competition="C", opponent=opp, opponent_id=opp_id,
                 opponent_noc=noc, score_for=sf, score_against=sa, sets=sets)


def placed(day, rank, finish, *, archive="national", filters=NRT):
    kind = "n" if archive == "national" else "w"
    return Round(aai_id="A", archive=archive, event_id=f"{kind}:{day}", competition_id=f"{kind}:{day}",
                 competition=f"C {day}", day=date.fromisoformat(day), category="RM70", filters=filters,
                 score=680.0, rounds=1, rank=rank, finish=finish)


SIX = [("2025-01-10", 670.0), ("2025-03-01", 673.0), ("2025-06-12", 678.0),
       ("2025-10-27", 677.0), ("2026-01-25", 688.0), ("2026-05-15", 682.0)]


def test_trend_is_a_theil_sen_rate_from_six_rounds_over_a_year():
    assert trend([rnd(d, s) for d, s in SIX]) == {"per_year": 9.1, "observed": 8.7, "rounds": 6, "months": 16.1}


def test_below_six_rounds_the_trend_is_the_observed_change_only():
    assert trend([rnd(d, s) for d, s in SIX[1:]]) == {"per_year": None, "observed": 6.3, "rounds": 5, "months": 14.5}
    assert trend([rnd(d, s) for d, s in SIX[:3]]) is None


def test_consistency_is_the_spread_of_the_latest_twelve():
    four = [rnd(f"2026-0{i + 1}-10", s) for i, s in enumerate([680.0, 684.0, 676.0, 690.0])]
    assert consistency(four) == {"sd": 6.0, "cv": 0.88, "rounds": 4}
    assert consistency(four[:3]) is None
    scores = [600.0, 680.0, 684.0, 676.0, 690.0, 681.0, 683.0, 679.0, 686.0, 682.0, 677.0, 688.0, 685.0]
    thirteen = [rnd(f"20{25 + i // 12}-{i % 12 + 1:02d}-10", s) for i, s in enumerate(scores)]
    assert consistency(thirteen) == {"sd": 4.3, "cv": 0.63, "rounds": 12}


def test_conversion_counts_finishes_against_seeds():
    rounds = [placed("2026-01-10", 1, 1), placed("2026-02-10", 4, 2), placed("2026-03-10", 2, 5),
              placed("2026-04-10", 8, 8), placed("2026-05-10", 3, None)]
    assert conversion(rounds) == {"n": 4, "better": 1, "same": 2, "worse": 1, "median_move": 0.0}
    assert conversion([placed("2026-05-10", 3, None)]) is None


def test_match_play_by_round_close_matches_and_opponents():
    matches = [bout(True, "R16", sf=6, sa=4, opp="Arjun", opp_id="AAI-9"),
               bout(True, "Quarter", sf=7, sa=1, opp="Arjun", opp_id="AAI-9"),
               bout(False, "Semi", sf=5, sa=6, opp="Tarun", opp_id="AAI-7"),
               bout(True, "R16", sf=6, sa=2, opp="Tarun", opp_id="AAI-7"),
               bout(True, "Final", sf=6, sa=5, opp="Arjun", opp_id="AAI-9"),
               bout(False, "5th-6th", sf=2, sa=6, opp="Neeraj", opp_id="AAI-5"),
               bout(True, "Lower bracket", opp="Neeraj", opp_id="AAI-5"),
               bout(True, "R16", walkover=True, opp="X", opp_id="AAI-1")]
    play = match_play(matches)
    assert play["by_round"] == [
        {"round": "R16", "wins": 2, "losses": 0, "win_pct": None},
        {"round": "Quarter", "wins": 1, "losses": 0, "win_pct": None},
        {"round": "Semi", "wins": 0, "losses": 1, "win_pct": None},
        {"round": "Final", "wins": 1, "losses": 0, "win_pct": None},
        {"round": "Place matches", "wins": 0, "losses": 1, "win_pct": None},
        {"round": "Lower bracket", "wins": 1, "losses": 0, "win_pct": None}]
    assert play["close"] == {"matches": 3, "wins": 2, "losses": 1, "win_pct": None}
    assert play["opponents"] == [
        {"name": "Arjun", "id": "AAI-9", "noc": None, "wins": 3, "losses": 0},
        {"name": "Neeraj", "id": "AAI-5", "noc": None, "wins": 1, "losses": 1},
        {"name": "Tarun", "id": "AAI-7", "noc": None, "wins": 1, "losses": 1}]
    assert match_play([bout(True, walkover=True)]) is None


def test_abroad_summarises_world_events_and_nations():
    rounds = [placed("2025-06-10", 5, 9, archive="international", filters=WC),
              placed("2025-07-10", 12, None, archive="international", filters=WC),
              placed("2025-08-10", 20, 17, archive="international", filters=WC),
              placed("2025-09-10", 1, 1)]
    matches = [bout(True, archive="international", filters=WC, opp="Kim", noc="KOR"),
               bout(False, archive="international", filters=WC, opp="Lee", noc="KOR"),
               bout(False, archive="international", filters=WC, opp="Kim", noc="KOR"),
               bout(True, archive="international", filters=WC, opp="Ellison", noc="USA"),
               bout(True, "Final")]
    assert abroad(rounds, matches) == {
        "events": 3, "median_rank": 12, "best_rank": 5, "best_finish": 9,
        "matches": 4, "wins": 2, "losses": 2, "win_pct": None,
        "nations": [{"noc": "KOR", "wins": 1, "losses": 2}, {"noc": "USA", "wins": 1, "losses": 0}]}
    assert abroad([placed("2025-09-10", 1, 1)], [bout(True, "Final")]) is None


def test_abroad_lists_every_nation_met_not_just_the_top_ten():
    matches = [bout(True, archive="international", filters=WC, opp=f"P{n}", opp_id=f"O{n}", noc=f"A{n:02d}")
               for n in range(1, 12)]
    result = abroad([], matches)
    assert len(result["nations"]) == 11
    assert [n["noc"] for n in result["nations"]] == [f"A{n:02d}" for n in range(1, 12)]


def test_abroad_excludes_india_from_nations_but_counts_the_match():
    matches = [bout(True, archive="international", filters=WC, opp="Rahul", noc="IND"),
               bout(True, archive="international", filters=WC, opp="Kim", noc="KOR")]
    result = abroad([], matches)
    assert result["matches"] == 2 and result["wins"] == 2
    assert result["nations"] == [{"noc": "KOR", "wins": 1, "losses": 0}]


def test_the_headline_block_carries_the_new_numbers():
    block = headline([rnd(d, s) for d, s in SIX], [], [], today=TODAY)
    assert {"trend", "consistency", "conversion", "match_play", "abroad"} <= set(block)
    assert block["trend"]["per_year"] == 9.1 and block["match_play"] is None and block["abroad"] is None


def test_headline_trend_is_windowed_to_the_ratings_two_years():
    six = [rnd(d, s) for d, s in SIX]
    old = rnd("2020-01-10", 600.0)
    assert headline([old] + six, [], [], today=TODAY)["trend"] == trend(six)


# ---------------------------------------------------------------- the head-to-head arrow average

def test_h2h_arrow_average_counts_matches_only_and_never_qualification():
    # 147 + 144 points over 15 + 15 arrows is 9.70. The two qualification rounds in MIXED are ignored.
    block = h2h_arrow_average(MIXED["matches"], MIXED["rr"], today=TODAY, bow="compound")
    assert block["value"] == 9.70 and block["arrows"] == 30
    assert (block["elimination_matches"], block["round_robin_matches"]) == (1, 1)
    # the same matches through arrow_average, with the rounds, give a different figure
    assert arrow_average(**MIXED, today=TODAY, bow="compound")["value"] == 9.33


def test_h2h_arrow_average_sums_before_dividing():
    # 150 over 15 and 18 over 2: 168 points over 17 arrows is 9.88, not the 9.5 the two averages would mean.
    block = h2h_arrow_average([shot("2026-06-01", 150.0, 15), shot("2026-06-02", 18.0, 2)], [], today=TODAY, bow="compound")
    assert block == {"value": 9.88, "arrows": 17, "elimination_matches": 2, "round_robin_matches": 0}


def test_h2h_arrow_average_leaves_recurve_elimination_out_as_the_arrow_average_does():
    """Recurve elimination is set play, so its arrow figures are not comparable; the existing
    arrow_average excludes them and this follows that judgment rather than inventing a second one."""
    recurve = h2h_arrow_average(MIXED["matches"], MIXED["rr"], today=TODAY, bow="recurve")
    assert recurve == {"value": 9.6, "arrows": 15, "elimination_matches": 0, "round_robin_matches": 1}
    assert h2h_arrow_average(MIXED["matches"], [], today=TODAY, bow="recurve") is None


def test_h2h_arrow_average_looks_back_365_days():
    old = h2h_arrow_average([shot("2025-09-01", 150.0, 15)], [robin("2025-09-01", 150, 15)], today=TODAY, bow="compound")
    assert old is None
    edge = h2h_arrow_average([shot("2025-09-24", 144.0, 15)], [], today=TODAY, bow="compound")
    assert edge["value"] == 9.6


def test_h2h_arrow_average_ignores_what_cannot_count():
    junk = h2h_arrow_average(
        [shot("2026-05-03", None, None), shot("2026-05-04", 150.0, 15, walkover=True), shot("2026-05-05", 150.0, 0)],
        [robin("2026-05-06", None, None)], today=TODAY, bow="compound")
    assert junk is None       # set points only, a walkover, and no arrows


def test_the_headline_carries_the_h2h_average_per_filter():
    blocks = by_filter(MIXED["rounds"], MIXED["matches"], MIXED["rr"], today=TODAY,
                       filters=["all", "nrt", "world_cup"], bow="compound")
    assert blocks["all"]["h2h_arrow_avg"]["value"] == 9.70
    assert blocks["world_cup"]["h2h_arrow_avg"] is None      # no match carries that filter
