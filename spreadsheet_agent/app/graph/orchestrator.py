"""Plan orchestration: dispatch and advance execution steps."""

from __future__ import annotations

from typing import Any

from spreadsheet_agent.app.graph.query_extract import looks_like_product_item, resolve_item_query
from spreadsheet_agent.app.graph.state import AgentState

_ACTION_TO_NODE = {
    "clarify": "ask_clarification",
    "count_blocks": "count_blocks",
    "semantic_search": "retrieve_chunks",
    "hydrate_blocks": "hydrate_blocks",
    "scan_metric": "scan_workbook_metrics",
    "fetch_evidence": "fetch_ui_evidence",
    "synthesize": "synthesize_answer",
}


def orchestrator_route(state: AgentState) -> str:
    plan = state.get("plan") or []
    idx = _effective_plan_index(state)

    if idx >= len(plan):
        return "synthesize_answer"

    action = plan[idx].get("action", "synthesize")
    node = _ACTION_TO_NODE.get(action, "synthesize_answer")

    return node


def _effective_plan_index(state: AgentState) -> int:
    """Skip invalid steps without mutating state (advance_plan handles persistence)."""
    plan = state.get("plan") or []
    idx = state.get("plan_index", 0)
    while idx < len(plan):
        action = plan[idx].get("action")
        if action == "scan_metric":
            analysis = state.get("intent_analysis") or {}
            item = resolve_item_query(state.get("query", ""), analysis)
            if not item or not looks_like_product_item(item):
                idx += 1
                continue
        break
    return idx


def advance_plan(state: AgentState) -> dict[str, Any]:
    plan = state.get("plan") or []
    idx = state.get("plan_index", 0)
    log = list(state.get("execution_log") or [])

    if idx < len(plan):
        completed = plan[idx].get("action", "unknown")
        if not any(e.get("action") == completed and e.get("status") == "completed" for e in log):
            log.append(
                {
                    "action": completed,
                    "status": "completed",
                    "summary": _step_summary(state, completed),
                }
            )

    new_idx = idx + 1
    while new_idx < len(plan):
        action = plan[new_idx].get("action")
        if action == "scan_metric":
            analysis = state.get("intent_analysis") or {}
            item = resolve_item_query(state.get("query", ""), analysis)
            if not item or not looks_like_product_item(item):
                log.append(
                    {
                        "action": action,
                        "status": "skipped",
                        "summary": "No valid product SKU for metric scan",
                    }
                )
                new_idx += 1
                continue
        break

    return {"plan_index": new_idx, "execution_log": log}


def _step_summary(state: AgentState, action: str) -> str:
    if action == "count_blocks":
        summary = state.get("structure_summary") or {}
        return (
            f"Counted {summary.get('count', 0)} blocks on {summary.get('sheet_name', '?')}"
        )
    if action == "semantic_search":
        n = len(state.get("retrieved_chunks") or [])
        return f"Retrieved {n} chunks"
    if action == "hydrate_blocks":
        return f"Hydrated {len(state.get('context_blocks') or [])} blocks"
    if action == "scan_metric":
        scan = state.get("metric_scan_result") or {}
        if scan.get("rows"):
            return f"Found {len(scan['rows'])} metric row(s)"
        return scan.get("error", "metric scan finished")[:120]
    if action == "fetch_evidence":
        return f"Collected {len(state.get('cell_evidence') or [])} evidence block(s)"
    return action
