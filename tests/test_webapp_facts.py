"""The rules that decide which results count, tested without a database."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import (FLOOR, build_fields, build_international_matches,
                                    build_international_rounds, build_national_matches,
                                    build_national_rounds, build_round_robin,
                                    field_gaps, field_marks, medal_counts, national_placings)

DAY = date(2026, 5, 15)


def nat_row(total, round_no=1, *, distances=2, score_1=None, final_rank=None, printed_rank=None,
            ctype="Selection Trial", event_id=9):
    return {"aai_id": "AAI-1", "competition_id": 4, "competition": "Trial", "day": DAY,
            "ctype": ctype, "event_id": event_id, "bow_style": "Recurve", "gender": "Male",
            "age_level": "Senior", "distance_m": 70, "round_no": round_no, "total": total,
            "score_1": score_1, "distances_recorded": distances, "final_rank": final_rank,
            "printed_rank": printed_rank, "source": "trial.pdf"}


def test_a_trial_averages_its_full_rounds_and_has_no_single_rank():
    rows = [nat_row(682, 1, final_rank=1), nat_row(678, 2, final_rank=2), nat_row(686, 3, final_rank=1)]
    [r] = build_national_rounds(rows, {})
    assert r.score == 682.0 and r.rounds == 3 and r.rank is None
    assert r.category == "RM70" and r.filters == ("all", "national", "trial")
    assert r.competition_id == "n:4" and r.event_id == "n:9" and r.counts


def test_a_round_below_the_floor_is_left_out_of_the_average():
    [r] = build_national_rounds([nat_row(680, 1, final_rank=3), nat_row(FLOOR - 1, 2)], {})
    assert r.score == 680.0 and r.rounds == 1 and r.rank == 3 and r.counts


def test_only_below_floor_rounds_are_listed_but_never_counted():
    [r] = build_national_rounds([nat_row(350)], {})
    assert r.below_floor and not r.counts and r.score == 350.0


def test_a_single_distance_round_has_no_score():
    [r] = build_national_rounds([nat_row(None, distances=1, score_1=331, ctype="NRT")], {})
    assert r.single_distance and r.first_distance == 331 and r.score is None and not r.counts


def test_a_calculated_rank_is_marked():
    [printed] = build_national_rounds([nat_row(680, final_rank=4, printed_rank=4, ctype="NRT")], {})
    [calculated] = build_national_rounds([nat_row(680, final_rank=4, printed_rank=None, ctype="NRT")], {})
    assert not printed.rank_calculated and calculated.rank_calculated


def test_rounds_beyond_3_are_not_averaged():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3), nat_row(600, 4)]
    [r] = build_national_rounds(rows, {})
    assert r.score == 682.0 and r.rounds == 3


def test_placings_take_the_best_position_and_the_best_medal():
    rows = [{"aai_id": "AAI-1", "event_id": 9, "position": 3, "medal": "Bronze", "page": 40, "source": "a.pdf"},
            {"aai_id": "AAI-1", "event_id": 9, "position": 1, "medal": None, "page": 41, "source": "a.pdf"}]
    placings = national_placings(rows)
    assert placings[("AAI-1", 9)] == (1, "Bronze", 41, "a.pdf")
    [r] = build_national_rounds([nat_row(680, ctype="NRT")], placings)
    assert (r.finish, r.medal, r.page) == (1, "Bronze", 41)


def test_medal_counts_are_national_placings():
    rows = [{"aai_id": "AAI-1", "event_id": 1, "position": 1, "medal": "Gold"},
            {"aai_id": "AAI-1", "event_id": 2, "position": 2, "medal": "Silver"},
            {"aai_id": "AAI-1", "event_id": 3, "position": 1, "medal": "Gold"}]
    assert medal_counts(rows)["AAI-1"] == {"gold": 2, "silver": 1, "bronze": 0}


def test_international_rounds_carry_the_world_level():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    [r] = build_international_rounds([row], {("AAI-1", 3): (5, None)})
    assert r.archive == "international" and r.filters == ("all", "international", "world_cup")
    assert r.score == 691.0 and r.rank == 2 and r.finish == 5 and r.competition_id == "w:14535"


def match_row(bow, score_for, score_against, won=True):
    return {"aai_id": "AAI-1", "competition_id": 4, "competition": "NRT", "day": DAY, "ctype": "NRT",
            "bow_style": bow, "gender": "Male", "distance_m": 70 if bow == "Recurve" else 50,
            "round": "1/8", "score_for": score_for, "score_against": score_against,
            "opponent": "ARJUN  KUMAR", "opponent_id": "AAI-9",
            "went_to_shoot_off": False, "won": won}


def test_national_compound_matches_give_arrow_points_and_spot_walkovers():
    [played] = build_national_matches([match_row("Compound", 147, 144)])
    assert played.points == 147.0 and played.arrows == 15 and not played.walkover
    [walkover] = build_national_matches([match_row("Compound", 150, 0)])
    assert walkover.walkover and walkover.points is None


def test_national_recurve_matches_have_set_points_only():
    [m] = build_national_matches([match_row("Recurve", 6, 4)])
    assert m.points is None and m.arrows is None and not m.walkover and m.category == "RM70"


def test_international_matches_use_the_arrow_table():
    base = {"aai_id": "AAI-1", "match_id": 1, "competition_id": 7, "competition": "Madrid WC", "day": DAY,
            "level": "World Cup", "bow_style": "Recurve", "gender": "Male", "distance_m": 70, "round": "1/16",
            "match_mode": "Set", "score_for": 6, "score_against": 5,
            "opponent": "KIM Woojin", "opponent_noc": "KOR", "opponent_id": None,
            "won": True, "went_to_shoot_off": False}
    [with_arrows] = build_international_matches([{**base, "points": 140, "arrows": 15}])
    [without] = build_international_matches([{**base, "points": None, "arrows": None}])
    assert (with_arrows.points, with_arrows.arrows) == (140.0, 15)
    assert (without.points, without.arrows) == (None, None)


def test_a_national_match_names_its_opponent_and_its_scoring():
    [m] = build_national_matches([match_row("Recurve", 6, 4)])
    assert (m.opponent, m.opponent_id, m.opponent_noc, m.competition) == ("Arjun Kumar", "AAI-9", None, "NRT")
    assert (m.score_for, m.score_against, m.sets, m.close) == (6, 4, True, True)
    [c] = build_national_matches([match_row("Compound", 150, 140)])
    assert (c.sets, c.close) == (False, False)


def test_closeness_is_two_set_points_or_three_arrow_points():
    assert build_national_matches([match_row("Recurve", 7, 3)])[0].close is False
    assert build_national_matches([match_row("Compound", 147, 144)])[0].close is True
    assert build_national_matches([match_row("Compound", None, None)])[0].close is None


def test_an_international_match_knows_the_opponents_nation():
    base = {"aai_id": "AAI-1", "match_id": 1, "competition_id": 7, "competition": "Madrid WC", "day": DAY,
            "level": "World Cup", "bow_style": "Recurve", "gender": "Male", "distance_m": 70,
            "round": "R16", "match_mode": "Set", "score_for": 6, "score_against": 5,
            "opponent": "KIM Woojin", "opponent_noc": "KOR", "opponent_id": None,
            "won": True, "went_to_shoot_off": True, "points": None, "arrows": None}
    [m] = build_international_matches([base])
    assert (m.opponent, m.opponent_noc, m.opponent_id, m.competition) == ("Kim Woojin", "KOR", None, "Madrid WC")
    assert (m.sets, m.close, m.shoot_off) == (True, True, True)
    [t] = build_international_matches([{**base, "match_mode": "Total", "score_for": 145, "score_against": 149}])
    assert (t.sets, t.close) == (False, False)


def test_round_robin_rows():
    [r] = build_round_robin([{"aai_id": "AAI-1", "competition_id": 6, "day": DAY,
                               "ctype": "Selection Trial", "bow_style": "Recurve", "gender": "Male",
                               "distance_m": 70, "score": 144, "arrows": 15, "won": True}])
    assert (r.score, r.arrows, r.won, r.category) == (144, 15, True, "RM70")
    assert r.filters == ("all", "national", "trial")


FIELD10 = [700, 695, 690, 688, 685, 684, 680, 679, 670, 660]


def test_a_gap_is_against_the_best_other_score_and_the_top_8_mean():
    assert field_gaps(690, FIELD10) == (-10.0, 2.375)      # top-8 mean 687.625
    assert field_gaps(700, FIELD10) == (5.0, 12.375)        # the leader's margin over 2nd
    assert field_gaps(660, FIELD10) == (-40.0, -27.625)


def test_a_tie_for_the_top_is_a_gap_of_zero():
    assert field_gaps(700, [700, 700, 690, 688, 685, 684, 680, 679]) == (0.0, 11.75)


def test_a_field_under_8_or_a_score_outside_it_gives_no_gap():
    assert field_gaps(690, FIELD10[:7]) is None
    assert field_gaps(691, FIELD10) is None
    assert field_gaps(None, FIELD10) is None


def test_fields_hold_every_counting_total_best_first():
    fields = build_fields([{"event_id": 9, "round_no": 1, "total": 650},
                           {"event_id": 9, "round_no": 1, "total": 690},
                           {"event_id": 9, "round_no": 2, "total": 670}],
                          [{"event_id": 3, "total": 640}, {"event_id": 3, "total": 691}])
    assert fields == {("n:9", 1): [690, 650], ("n:9", 2): [670], ("w:3", 1): [691, 640]}


R1 = [690, 688, 686, 684, 682, 680, 678, 676]
R2 = [686, 684, 682, 680, 678, 676, 674, 672]
R3 = [686, 680, 679, 678, 677, 676, 675, 674]
TRIAL_FIELDS = {("n:9", 1): R1, ("n:9", 2): R2, ("n:9", 3): R3, ("n:9", 4): [600] * 8}


def test_a_trial_averages_its_round_gaps_like_its_scores():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3), nat_row(600, 4)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.score == 682.0
    assert r.gap_leader == -3.33 and r.gap_top8 == 1.96   # (-8, -8, +6) and (-1, -1, +7.875)


def test_a_round_below_the_floor_has_no_gap():
    rows = [nat_row(682, 1), nat_row(FLOOR - 1, 2), nat_row(686, 3)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.score == 684.0 and r.gap_leader == -1.0 and r.gap_top8 == 3.44


def test_no_field_means_no_gap_and_single_distance_has_none():
    [r] = build_national_rounds([nat_row(682, 1)], {})
    assert r.gap_leader is None and r.gap_top8 is None
    [s] = build_national_rounds([nat_row(None, distances=1, score_1=331, ctype="NRT")], {}, TRIAL_FIELDS)
    assert s.gap_leader is None


def test_an_international_gap_is_against_the_whole_world_field():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    world = {("w:3", 1): [695, 691, 690, 688, 686, 685, 684, 683, 680]}
    [r] = build_international_rounds([row], {}, world)
    assert r.gap_leader == -4.0 and r.gap_top8 == round(691 - 687.75, 2)


def test_marks_are_the_best_other_score_and_the_top_8_mean():
    assert field_marks(690, FIELD10) == (700.0, 687.625)
    assert field_marks(700, FIELD10) == (695.0, 687.625)      # the leader's line is the runner-up
    assert field_marks(700, [700, 700, 690, 688, 685, 684, 680, 679]) == (700.0, 688.25)
    assert field_marks(690, FIELD10[:7]) is None


def test_a_trial_averages_its_lines_like_its_scores():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3), nat_row(600, 4)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.best_other == 685.33 and r.top8_mean == 680.04   # (690, 686, 680) and (683, 679, 678.125)
    assert round(r.score - r.best_other, 2) == r.gap_leader and round(r.score - r.top8_mean, 2) == r.gap_top8


def test_lines_skip_the_rounds_the_gaps_skip():
    rows = [nat_row(682, 1), nat_row(FLOOR - 1, 2), nat_row(686, 3)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.best_other == 685.0 and r.top8_mean == 680.56


def test_no_field_means_no_lines():
    [r] = build_national_rounds([nat_row(682, 1)], {})
    assert r.best_other is None and r.top8_mean is None


def test_an_international_line_is_the_world_field():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    [r] = build_international_rounds([row], {}, {("w:3", 1): [695, 691, 690, 688, 686, 685, 684, 683, 680]})
    assert r.best_other == 695.0 and r.top8_mean == 687.75


def test_a_short_field_in_any_counted_round_gives_no_gap_at_all():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3)]
    fields = {**TRIAL_FIELDS, ("n:9", 2): [686, 684, 682, 680, 678]}
    [r] = build_national_rounds(rows, {}, fields)
    assert r.score == 682.0
    assert r.gap_leader is None and r.gap_top8 is None
    assert r.best_other is None and r.top8_mean is None
