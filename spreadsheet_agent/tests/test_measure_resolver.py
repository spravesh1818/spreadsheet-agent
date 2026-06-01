from spreadsheet_agent.app.metrics.measure_resolver import resolve_measure_from_query


def test_starting_inventory_not_on_hand():
    resolution = resolve_measure_from_query(
        "Starting inventory of BIG NOISE LGR 6P 12OZ NR"
    )
    assert resolution.measure_group == "starting_inventory"
    assert not resolution.ambiguous


def test_units_on_hand_resolves():
    resolution = resolve_measure_from_query(
        "units on hand for BIG NOISE LGR 12Z INV"
    )
    assert resolution.measure_group == "on_hand_units"
    assert not resolution.ambiguous


def test_bare_inventory_is_ambiguous():
    resolution = resolve_measure_from_query(
        "inventory for BIG NOISE LGR 12Z INV"
    )
    assert resolution.ambiguous
    assert resolution.measure_group is None
