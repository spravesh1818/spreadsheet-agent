from spreadsheet_agent.app.graph.query_extract import (
    extract_item_name,
    is_structure_count_query,
    is_workbook_metric_query,
    strip_trailing_sheet_suffix,
)

ITEM_6P = "BIG NOISE LGR 6P 12OZ NR"
DASHBOARD_QUERY = f"Current inventory of {ITEM_6P} in Dashboard"


def test_structure_count_not_workbook_metric():
    q = "How many tables are there on the Dashboard?"
    assert is_structure_count_query(q)
    assert not is_workbook_metric_query(q)
    assert extract_item_name(q) is None


def test_inventory_in_sheet_pattern():
    q = "What is the total Current On Hand in Units of BIG NOISE LGR 12Z INV in sheet 2-10"
    assert is_workbook_metric_query(q)
    assert extract_item_name(q) == "BIG NOISE LGR 12Z INV"


def test_inventory_with_sheet_name_suffix():
    assert extract_item_name(DASHBOARD_QUERY) == ITEM_6P
    assert is_workbook_metric_query(DASHBOARD_QUERY)


def test_strip_trailing_sheet_with_catalog():
    raw = f"{ITEM_6P} in Dashboard"
    assert strip_trailing_sheet_suffix(raw, ["Dashboard", "Data"]) == ITEM_6P


def test_current_inv_phrasing():
    q = f"Current inv. of {ITEM_6P} in Dashboard"
    assert extract_item_name(q, sheet_names=["Dashboard"]) == ITEM_6P
    assert is_workbook_metric_query(q, sheet_names=["Dashboard"])
