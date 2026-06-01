from spreadsheet_agent.app.metrics.header_matcher import match_item_column, match_measure_column


def test_match_on_hand_units_header():
    cols = ["Item Names", "Current On Hand in Units"]
    assert match_measure_column("units on hand", cols) == "Current On Hand in Units"
    assert match_item_column(cols) == "Item Names"


def test_match_current_inv_dashboard():
    cols = ["Item", "col_2", "Current Inv.", "Weekly Avg. ROS"]
    assert match_measure_column("units on hand", cols) == "Current Inv."
    assert match_item_column(cols) == "Item"


def test_excludes_decimal_cases_by_default():
    cols = ["Product ID", "On Hand Decimal Cases"]
    assert match_measure_column("units on hand", cols) is None
