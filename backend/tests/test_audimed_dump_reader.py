"""The dump reader, tested against the SQL shapes that break naive parsers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "audimed"))

import pytest

import dump_reader as D

SAMPLE = """
INSERT INTO `users` (`id`, `userName`, `password`) VALUES
(1, 'admin', '$2b$10$secret');

INSERT INTO `patients` (`id`, `name`, `comment`, `pta_ac_r_onek`) VALUES
(7, 'A. Person', 'line one
line two, with a comma', '25'),
(8, 'O\\'Neil', 'it''s fine', NULL);
"""


def test_reads_only_the_patients_table():
    rows = D.parse_inserts(SAMPLE)
    assert [r["id"] for r in rows] == [7, 8]
    assert all("password" not in r for r in rows)


def test_multiline_and_comma_inside_a_string_stay_one_value():
    row = D.parse_inserts(SAMPLE)[0]
    assert row["comment"] == "line one\nline two, with a comma"


def test_both_quote_escapes_are_decoded():
    rows = D.parse_inserts(SAMPLE)
    assert rows[1]["name"] == "O'Neil"
    assert rows[1]["comment"] == "it's fine"


def test_null_is_none_not_the_string_null():
    assert D.parse_inserts(SAMPLE)[1]["pta_ac_r_onek"] is None


def test_a_row_with_the_wrong_value_count_is_refused():
    bad = "INSERT INTO `patients` (`id`, `name`) VALUES\n(1, 'x', 'extra');"
    with pytest.raises(ValueError, match="3 values for 2 columns"):
        D.parse_inserts(bad)
