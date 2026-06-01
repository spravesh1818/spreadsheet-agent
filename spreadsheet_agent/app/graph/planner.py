"""Plan creation: deterministic rules first, then LLM fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from spreadsheet_agent.app.graph.plan_rules import try_deterministic_plan
from spreadsheet_agent.app.graph.plan_schema import normalize_plan
from spreadsheet_agent.app.graph.state import AgentState
from spreadsheet_agent.app.llm.factory import get_chat_llm

logger = logging.getLogger(__name__)

_PLANNER_SYSTEM = """You are a spreadsheet agent planner. Given intent analysis and the user question,
return JSON: {"plan": [{"action": "...", "params": {}, "rationale": "..."}, ...]}.

Allowed actions only:
- clarify — ask user to specify sheet
- count_blocks — params: sheet_name (required), block_type optional (table|timeline|kpi_card|title)
- semantic_search — params: sheet_name optional, block_type optional
- hydrate_blocks — params: {} (run after semantic_search)
- scan_metric — params: sheet_name optional (inventory SKU lookup)
- fetch_evidence — params: {} (cell-level values)
- synthesize — always last step

Rules:
- Structure count questions ("how many tables") → count_blocks then synthesize
- Product inventory with SKU → scan_metric then synthesize (not count_blocks)
- Exploratory questions → semantic_search, hydrate_blocks, synthesize
- Data/cell questions → add fetch_evidence before synthesize
- Never use scan_metric for counting tables or blocks
"""


def create_plan(state: AgentState, store) -> dict[str, Any]:
    query = state["query"]
    intent_analysis = state.get("intent_analysis") or {}

    deterministic = try_deterministic_plan(query, intent_analysis)
    if deterministic is not None:
        logger.info("Using deterministic plan (%d steps)", len(deterministic))
        return {"plan": deterministic, "plan_index": 0}

    sheet_catalog = ", ".join(store.sheet_names[:30])
    plan = _llm_plan(query, intent_analysis, sheet_catalog)
    return {"plan": plan, "plan_index": 0}


def _llm_plan(
    query: str,
    intent_analysis: dict[str, Any],
    sheet_catalog: str,
) -> list[dict[str, Any]]:
    try:
        llm = get_chat_llm("router")
        structured = llm.bind(response_format={"type": "json_object"})
        resp = structured.invoke(
            [
                SystemMessage(content=_PLANNER_SYSTEM),
                HumanMessage(
                    content=json.dumps(
                        {
                            "query": query,
                            "intent_analysis": intent_analysis,
                            "sheet_resolution": intent_analysis.get("sheet_resolution"),
                            "valid_sheets": sheet_catalog,
                        },
                        default=str,
                    )
                ),
            ]
        )
        content = resp.content
        if isinstance(content, list):
            content = "".join(b.get("text", "") for b in content if isinstance(b, dict))
        data = json.loads(content)
        raw_plan = data.get("plan", [])
        if isinstance(raw_plan, list) and raw_plan:
            return normalize_plan(raw_plan)
    except Exception as e:
        logger.warning("LLM planner failed (%s); using fallback plan", e)

    return normalize_plan(
        [
            {"action": "semantic_search", "params": {}, "rationale": "fallback retrieve"},
            {"action": "hydrate_blocks", "params": {}, "rationale": "fallback hydrate"},
            {"action": "synthesize", "params": {}, "rationale": "fallback answer"},
        ]
    )
