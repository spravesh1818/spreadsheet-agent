from spreadsheet_agent.app.graph.orchestrator import advance_plan, orchestrator_route


def test_orchestrator_routes_count_blocks():
    state = {
        "plan": [
            {"action": "count_blocks", "params": {"sheet_name": "Dashboard"}},
            {"action": "synthesize", "params": {}},
        ],
        "plan_index": 0,
        "query": "How many tables on Dashboard?",
        "intent_analysis": {},
    }
    assert orchestrator_route(state) == "count_blocks"


def test_advance_plan_increments_index():
    state = {
        "plan": [
            {"action": "count_blocks", "params": {}},
            {"action": "synthesize", "params": {}},
        ],
        "plan_index": 0,
        "structure_summary": {"count": 11, "sheet_name": "Dashboard"},
        "execution_log": [],
    }
    out = advance_plan(state)
    assert out["plan_index"] == 1
    assert any(e["action"] == "count_blocks" for e in out["execution_log"])


def test_skip_invalid_scan_metric_at_orchestrator():
    from spreadsheet_agent.app.graph.build_graph import _orchestrator_passthrough

    state = {
        "plan": [
            {"action": "scan_metric", "params": {}},
            {"action": "synthesize", "params": {}},
        ],
        "plan_index": 0,
        "query": "How many tables on Dashboard?",
        "intent_analysis": {"item_query": None},
        "execution_log": [],
    }
    out = _orchestrator_passthrough(state)
    assert out.get("plan_index") == 1
    assert any(e["status"] == "skipped" for e in out.get("execution_log", []))
    assert orchestrator_route({**state, **out}) == "synthesize_answer"
