"""Deterministic plan templates from intent analysis."""

from __future__ import annotations

import re
from typing import Any

from spreadsheet_agent.app.graph.plan_schema import PlanStep
from spreadsheet_agent.app.graph.query_extract import (
    extract_item_name,
    is_structure_count_query,
    is_workbook_metric_query,
    looks_like_product_item,
)

_BLOCK_TYPE_ALIASES = {
    "table": "table",
    "tables": "table",
    "timeline": "timeline",
    "timelines": "timeline",
    "kpi": "kpi_card",
    "kpi_card": "kpi_card",
    "kpis": "kpi_card",
    "title": "title",
    "titles": "title",
}


def infer_block_type_from_query(query: str) -> str | None:
    q = query.lower()
    for word, block_type in _BLOCK_TYPE_ALIASES.items():
        if re.search(rf"\b{re.escape(word)}\b", q):
            return block_type
    return None


def _sheet_context(intent_analysis: dict[str, Any]) -> tuple[str | None, str]:
    sr = intent_analysis.get("sheet_resolution") or {}
    primary = sr.get("primary_sheet") or intent_analysis.get("sheet_name")
    scope = sr.get("scope") or "single"
    return primary, scope


def try_deterministic_plan(
    query: str,
    intent_analysis: dict[str, Any],
) -> list[dict[str, Any]] | None:
    """Return a fixed plan when heuristics are confident, else None for LLM planner."""
    goal = intent_analysis.get("goal", "")
    primary, scope = _sheet_context(intent_analysis)
    block_type = intent_analysis.get("block_type") or infer_block_type_from_query(query)

    if intent_analysis.get("needs_clarification") or scope == "clarify":
        return [
            PlanStep(action="clarify", rationale="Sheet or entity ambiguous").to_dict(),
        ]

    if goal == "structure_count":
        sheet = primary
        if not sheet:
            cands = (intent_analysis.get("sheet_resolution") or {}).get(
                "candidate_sheets"
            ) or []
            sheet = cands[0]["sheet_name"] if cands else None
        if not sheet:
            return [
                PlanStep(action="clarify", rationale="Could not resolve sheet").to_dict(),
            ]
        params: dict[str, Any] = {"sheet_name": sheet}
        if block_type:
            params["block_type"] = block_type
        return [
            PlanStep(
                action="count_blocks",
                params=params,
                rationale="Count blocks by type on sheet",
            ).to_dict(),
            PlanStep(action="synthesize", rationale="Report count").to_dict(),
        ]

    sheet_names = (intent_analysis.get("sheet_resolution") or {}).get(
        "candidate_sheets"
    )
    names = [c["sheet_name"] for c in sheet_names] if sheet_names else None
    if goal == "workbook_metric" and is_workbook_metric_query(
        query, sheet_names=names
    ):
        item = intent_analysis.get("item_query") or extract_item_name(
            query, sheet_names=names
        )
        if item and looks_like_product_item(item):
            params: dict[str, Any] = {}
            if scope == "single" and primary:
                params["sheet_name"] = primary
            steps = [
                PlanStep(
                    action="scan_metric",
                    params=params,
                    rationale="Scan inventory grids for SKU",
                ),
                PlanStep(action="synthesize", rationale="Format metric results"),
            ]
            return [s.to_dict() for s in steps]

    if goal in ("navigation", "summary", "structure") and not is_workbook_metric_query(
        query
    ):
        params: dict[str, Any] = {}
        if scope == "single" and primary:
            params["sheet_name"] = primary
        if block_type:
            params["block_type"] = block_type
        steps = [
            PlanStep(
                action="semantic_search",
                params=params,
                rationale="Retrieve relevant blocks",
            ),
            PlanStep(
                action="hydrate_blocks",
                params={},
                rationale="Load block context",
            ),
        ]
        if goal == "data" or _needs_cell_evidence(query):
            steps.append(
                PlanStep(action="fetch_evidence", rationale="Load cell values")
            )
        steps.append(PlanStep(action="synthesize", rationale="Answer from context"))
        return [s.to_dict() for s in steps]

    return None


def _needs_cell_evidence(query: str) -> bool:
    q = query.lower()
    return bool(
        re.search(r"\b[A-Z]{1,3}\d+\b", query)
        or "cell" in q
        or "value" in q
        or "formula" in q
    )


def detect_goal(query: str, sheet_names: list[str] | None = None) -> str:
    q = query.lower()
    if is_structure_count_query(query):
        return "structure_count"
    if is_workbook_metric_query(query, sheet_names=sheet_names):
        return "workbook_metric"
    if any(w in q for w in ("where", "locate", "which sheet", "find")):
        return "navigation"
    if any(w in q for w in ("cell", "value", "formula", "number in", "what is in")):
        return "data"
    if any(w in q for w in ("column", "header", "schema", "structure")):
        return "structure"
    if any(
        w in q
        for w in ("inventory", "current inv", "stock level", "on hand")
    ):
        return "workbook_metric"
    return "summary"
