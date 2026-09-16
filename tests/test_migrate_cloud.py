"""Which migrations may be applied to the cloud on their own.

HANDOFF.md, 2026-09-02: an additive migration can go straight to the cloud
through the project's own runner, so its recorded checksum matches the local
one. Anything carrying a drop column, drop table, drop constraint, truncate or
delete from goes through a cloud rebuild instead.
"""

from __future__ import annotations

import pytest

from database.migrate import destructive_statements


class TestDestructiveStatements:
    @pytest.mark.parametrize("sql, found", [
        ("alter table t drop column x;", ["drop column"]),
        ("DROP TABLE wa_events;", ["drop table"]),
        ("alter table t drop constraint c;", ["drop constraint"]),
        ("truncate athletes cascade;", ["truncate"]),
        ("delete from final_ranks where true;", ["delete from"]),
        ("alter table t drop   column x;", ["drop column"]),
    ])
    def test_each_destructive_phrase_is_found(self, sql, found) -> None:
        assert destructive_statements(sql) == found

    def test_an_additive_migration_is_clean(self) -> None:
        sql = ("create table if not exists t (a int);\n"
               "create index if not exists t_a on t (a);\n"
               "create or replace view v as select a from t;\n"
               "alter table t add column if not exists b int;")
        assert destructive_statements(sql) == []

    def test_a_phrase_inside_a_comment_does_not_count(self) -> None:
        """Migrations here explain themselves at length, destruction included."""
        sql = "-- the old loader used to truncate this table\ncreate table t (a int);"
        assert destructive_statements(sql) == []

    def test_several_phrases_are_each_reported_once(self) -> None:
        sql = "truncate a; truncate b; delete from c;"
        assert destructive_statements(sql) == ["delete from", "truncate"]

    def test_a_word_that_only_contains_a_phrase_does_not_count(self) -> None:
        assert destructive_statements("create table backdrop_tables (a int);") == []
