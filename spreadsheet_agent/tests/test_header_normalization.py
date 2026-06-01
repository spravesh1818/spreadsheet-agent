from spreadsheet_agent.app.metrics.column_aliases import normalize_measure_header
from spreadsheet_agent.app.metrics.header_matcher import score_measure_header


def test_normalize_starting_inv_date_suffix():
    assert normalize_measure_header("Starting Inv. 3/14") == "starting inv"


def test_starting_header_does_not_score_as_on_hand():
    score = score_measure_header(
        "Current On Hand in Units",
        "Starting inventory of BIG NOISE LGR 6P 12OZ NR",
        measure_group="starting_inventory",
    )
    assert score < 85
