from pathlib import Path

import pytest

from spreadsheet_agent.app.graph.query_extract import extract_item_name, is_workbook_metric_query
from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.metrics.measure_resolver import resolve_measure_from_query
from spreadsheet_agent.app.metrics.workbook_scanner import scan_item_metric

OUT = Path(__file__).resolve().parents[2] / "out"
ITEM = "BIG NOISE LGR 12Z INV"
ITEM_6P = "BIG NOISE LGR 6P 12OZ NR"


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_scan_single_sheet_2_10():
    store = ArtifactStore(OUT)
    result = scan_item_metric(
        store, ITEM, "units on hand", sheet_filter="2-10", query="units on hand"
    )
    assert len(result.rows) == 1
    assert result.rows[0].sheet_name == "2-10"
    assert result.rows[0].value == 396
    assert result.total == 396


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_scan_workbook_many_sheets():
    store = ArtifactStore(OUT)
    result = scan_item_metric(store, ITEM, "units on hand", query="units on hand")
    assert len(result.rows) >= 50
    assert result.total > 0
    sheets = {h.sheet_name for h in result.rows}
    assert "2-10" in sheets
    assert "11-03" in sheets


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_extract_item_from_query():
    q = "What is the total Current On Hand in Units of BIG NOISE LGR 12Z INV in sheet 2-10"
    assert extract_item_name(q) == ITEM
    assert is_workbook_metric_query(q)


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_grid_for_block():
    store = ArtifactStore(OUT)
    block = next(store.iter_table_blocks("2-10"))
    grid = store.grid_for_block(block["block_id"])
    assert grid.get((4, 2)) == 396


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_starting_inventory_missing_on_weekly_sheet():
    store = ArtifactStore(OUT)
    query = f"Starting inventory of {ITEM_6P}"
    result = scan_item_metric(
        store,
        ITEM_6P,
        "starting inventory",
        sheet_filter="02-09",
        query=query,
    )
    assert not result.rows
    assert result.error
    assert "not available on sheet `02-09`" in result.error
    assert result.suggestion == 'Did you mean "Current on hand units"?'


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_starting_inventory_on_data_sheet():
    store = ArtifactStore(OUT)
    ctx = store.sheet_scan_context("Data")
    if not ctx or not ctx["grid"].get((2, 2)):
        pytest.skip("recompile artifacts to include Data matrix values")

    query = f"Starting inventory of {ITEM_6P}"
    result = scan_item_metric(
        store,
        ITEM_6P,
        "starting inventory",
        sheet_filter="Data",
        query=query,
    )
    assert len(result.rows) == 1
    assert result.rows[0].sheet_name == "Data"
    assert result.rows[0].value == 6


def test_measure_resolver_starting_vs_on_hand():
    starting = resolve_measure_from_query(f"Starting inventory of {ITEM_6P}")
    on_hand = resolve_measure_from_query(f"units on hand for {ITEM}")
    assert starting.measure_group == "starting_inventory"
    assert on_hand.measure_group == "on_hand_units"

