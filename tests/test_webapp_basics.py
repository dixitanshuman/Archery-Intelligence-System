"""Category keys, the competition-type filter, and display names."""

from __future__ import annotations

from webapp_publisher.categories import DEFAULT_BENCHMARK, category_key, category_label
from webapp_publisher.filters import (FILTERS, international_tags, national_tags,
                                      present)
from webapp_publisher.names import tidy_name


def test_category_keys():
    assert category_key("Recurve", "Male", 70) == "RM70"
    assert category_key("Recurve", "Female", 60) == "RW60"
    assert category_key("Compound", "Women", "50") == "CW50"
    assert category_key("Barebow", "Male", 50) is None
    assert category_key("Recurve", "", 70) is None
    assert category_key("Recurve", "Male", None) is None


def test_category_labels_and_default_benchmarks():
    assert category_label("RM70") == "Recurve Men · 70 m"
    assert category_label("CW50") == "Compound Women · 50 m"
    assert DEFAULT_BENCHMARK["RW60"] == "RU18W"


def test_the_fourteen_filter_values_in_order():
    assert FILTERS == ("all", "national", "nrt", "trial", "nationals", "final_nrt",
                       "khelo", "national_games", "international", "olympics",
                       "world_ch", "world_cup", "continental", "other_intl")


def test_every_national_type_maps():
    for ctype, tag in [("NRT", "nrt"), ("Selection Trial", "trial"),
                       ("National Championship", "nationals"), ("Final NRT", "final_nrt"),
                       ("Final Women NRT", "final_nrt"), ("Khelo India Games", "khelo"),
                       ("National Games", "national_games")]:
        assert national_tags(ctype) == ("all", "national", tag)
    assert national_tags("Something New") == ("all", "national")


def test_every_world_level_maps():
    for level, tag in [("Olympic Games", "olympics"), ("World Championships", "world_ch"),
                       ("World Cup", "world_cup"), ("Continental Championships", "continental"),
                       ("Multisport Continental Event", "continental"),
                       ("International Event Circuits", "other_intl"),
                       ("Other International Event", "other_intl"),
                       ("Multisport World Event", "other_intl")]:
        assert international_tags(level) == ("all", "international", tag)


def test_present_keeps_filter_order():
    assert present([("all", "international", "world_cup"), ("all", "national", "nrt")]) == [
        "all", "national", "nrt", "international", "world_cup"]
    assert present([]) == []


def test_display_names_are_tidied():
    assert tidy_name("BOMMADEVARA DHIRAJ") == "Bommadevara Dhiraj"
    assert tidy_name("OJAS  PRAVIN DEOTALE") == "Ojas Pravin Deotale"
    assert tidy_name("Neeraj chauhan") == "Neeraj Chauhan"
    assert tidy_name("anna-maria k.") == "Anna-Maria K."
    assert tidy_name(None) == ""
