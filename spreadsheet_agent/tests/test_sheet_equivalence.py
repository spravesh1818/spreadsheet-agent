from spreadsheet_agent.app.graph.sheet_equivalence import (
    format_equivalence_summary,
    group_metric_rows,
)


def test_identical_mirror_group():
    rows = [
        {
            "sheet_name": "2-10",
            "item": "SKU",
            "matched_item": "SKU",
            "measure_header": "Current on hand units",
            "value": 396,
            "block_id": "a",
            "range": "A1",
        },
        {
            "sheet_name": "11-03",
            "item": "SKU",
            "matched_item": "SKU",
            "measure_header": "Current on hand units",
            "value": 396,
            "block_id": "b",
            "range": "B1",
        },
    ]
    groups = group_metric_rows(rows, measure_group="on_hand_units")
    mirror = [g for g in groups if g["group_type"] == "identical_mirror"]
    assert mirror
    assert len(mirror[0]["sheet_names"]) == 2
    summary = format_equivalence_summary(groups)
    assert "Same value" in summary


def test_conflicting_values():
    rows = [
        {
            "sheet_name": "2-10",
            "item": "SKU",
            "matched_item": "SKU",
            "measure_header": "On Hand",
            "value": 100,
            "block_id": "a",
            "range": "A1",
        },
        {
            "sheet_name": "11-03",
            "item": "SKU",
            "matched_item": "SKU",
            "measure_header": "On Hand",
            "value": 200,
            "block_id": "b",
            "range": "B1",
        },
    ]
    groups = group_metric_rows(rows, measure_group="on_hand_units")
    conflict = [g for g in groups if g["group_type"] == "conflicting"]
    assert conflict
