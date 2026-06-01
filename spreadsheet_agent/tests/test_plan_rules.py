from spreadsheet_agent.app.graph.plan_rules import try_deterministic_plan


def test_how_many_tables_plan():
    query = "How many tables are there on the Dashboard?"
    analysis = {
        "goal": "structure_count",
        "sheet_name": "Dashboard",
        "block_type": "table",
        "needs_clarification": False,
    }
    plan = try_deterministic_plan(query, analysis)
    assert plan is not None
    actions = [s["action"] for s in plan]
    assert actions == ["count_blocks", "synthesize"]
    assert plan[0]["params"]["sheet_name"] == "Dashboard"
    assert plan[0]["params"]["block_type"] == "table"


def test_inventory_metric_plan():
    query = "What is the total Current On Hand in Units of BIG NOISE LGR 12Z INV in sheet 2-10"
    analysis = {
        "goal": "workbook_metric",
        "sheet_name": "2-10",
        "item_query": "BIG NOISE LGR 12Z INV",
        "needs_clarification": False,
    }
    plan = try_deterministic_plan(query, analysis)
    assert plan is not None
    actions = [s["action"] for s in plan]
    assert "scan_metric" in actions
    assert actions[-1] == "synthesize"


def test_dashboard_inventory_plan():
    query = "Current inventory of BIG NOISE LGR 6P 12OZ NR in Dashboard"
    analysis = {
        "goal": "workbook_metric",
        "sheet_name": "Dashboard",
        "item_query": "BIG NOISE LGR 6P 12OZ NR",
        "sheet_resolution": {
            "scope": "single",
            "primary_sheet": "Dashboard",
            "candidate_sheets": [{"sheet_name": "Dashboard", "score": 0.95}],
        },
        "needs_clarification": False,
    }
    plan = try_deterministic_plan(query, analysis)
    assert plan is not None
    assert plan[0]["action"] == "scan_metric"
    assert plan[0]["params"].get("sheet_name") == "Dashboard"
