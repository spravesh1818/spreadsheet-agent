import pytest

from spreadsheet_agent.app.graph.sheet_resolve import resolve_sheet_name


SHEETS = ["Dashboard", "2-10", "2-17", "11-03", "10", "Sheet1"]


def test_cli_sheet_priority():
    match = resolve_sheet_name("anything", SHEETS, cli_sheet="2-10")
    assert match is not None
    assert match.sheet_name == "2-10"
    assert match.source == "cli"


def test_pattern_in_sheet():
    q = "Current On Hand in Units of BIG NOISE LGR 12Z INV in sheet 2-10"
    match = resolve_sheet_name(q, SHEETS)
    assert match is not None
    assert match.sheet_name == "2-10"
    assert match.source == "pattern"


def test_longest_catalog_match():
    q = "data on sheet 2-10 please"
    match = resolve_sheet_name(q, SHEETS)
    assert match is not None
    assert match.sheet_name == "2-10"


def test_no_false_short_match():
    q = "show sheet 10 only"
    match = resolve_sheet_name(q, SHEETS)
    assert match is not None
    assert match.sheet_name == "10"
