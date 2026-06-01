"""Intent analysis for plan-execute agent (goal and entities only)."""

from __future__ import annotations

from typing import Any

from spreadsheet_agent.app.graph.plan_rules import detect_goal, infer_block_type_from_query
from spreadsheet_agent.app.graph.query_extract import (
    extract_item_name,
    extract_measure_hint,
)
from spreadsheet_agent.app.graph.state import AgentState


def analyze_intent(state: AgentState, store) -> dict[str, Any]:
    query = state["query"]
    filters: dict[str, Any] = dict(state.get("filters") or {})

    sheet_names = list(getattr(store, "sheet_names", None) or [])
    goal = detect_goal(query, sheet_names=sheet_names)
    block_type = infer_block_type_from_query(query)
    item_query = extract_item_name(query, sheet_names=sheet_names)
    measure_hint = (
        extract_measure_hint(query)
        if item_query or goal == "workbook_metric"
        else None
    )

    intent_analysis = {
        "goal": goal,
        "sheet_name": filters.get("sheet_name"),
        "block_type": block_type,
        "item_query": item_query,
        "measure_hint": measure_hint,
        "needs_clarification": False,
    }

    intent = goal if goal != "structure_count" else "structure"
    if goal == "workbook_metric":
        intent = "workbook_metric"

    return {
        "intent": intent,
        "intent_analysis": intent_analysis,
        "filters": filters,
        "needs_clarification": False,
        "plan_index": 0,
        "execution_log": [],
    }
