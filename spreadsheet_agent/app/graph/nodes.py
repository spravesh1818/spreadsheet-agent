import json
import logging
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from spreadsheet_agent.app.graph.analyze import analyze_intent as _analyze_intent
from spreadsheet_agent.app.graph.context import compact_block
from spreadsheet_agent.app.graph.orchestrator import advance_plan, orchestrator_route
from spreadsheet_agent.app.graph.planner import create_plan as _create_plan
from spreadsheet_agent.app.graph.query_extract import (
    extract_measure_hint,
    resolve_item_query,
)
from spreadsheet_agent.app.graph.state import AgentState
from spreadsheet_agent.app.graph.structure import count_blocks as count_blocks_fn
from spreadsheet_agent.app.llm.factory import get_chat_llm
from spreadsheet_agent.app.graph.sheet_discovery import resolve_sheet_resolution
from spreadsheet_agent.app.graph.sheet_equivalence import (
    format_equivalence_summary,
    group_metric_rows,
)
from spreadsheet_agent.app.metrics.workbook_scanner import scan_item_metric, scan_result_to_dict

logger = logging.getLogger(__name__)

_store: Any = None
_retriever: Any = None
_catalog: dict[str, Any] | None = None


def configure(store, retriever, catalog: dict[str, Any] | None = None) -> None:
    global _store, _retriever, _catalog
    _store = store
    _retriever = retriever
    _catalog = catalog


def analyze_intent(state: AgentState) -> dict[str, Any]:
    return _analyze_intent(state, _store)


def resolve_sheets(state: AgentState) -> dict[str, Any]:
    return resolve_sheet_resolution(
        state,
        _store,
        _retriever,
        _catalog or {"sheets": {}, "sheet_names": _store.sheet_names},
    )


def create_plan(state: AgentState) -> dict[str, Any]:
    return _create_plan(state, _store)


def scan_workbook_metrics(state: AgentState) -> dict[str, Any]:
    query = state["query"]
    filters = state.get("filters") or {}
    analysis = state.get("intent_analysis") or {}
    item_name = resolve_item_query(query, analysis, sheet_names=_store.sheet_names)
    if not item_name:
        return {
            "metric_scan_result": {"error": "No product item identified for metric scan"},
            "scan_mode": "failed",
            "block_ids": [],
            "citations": [],
        }

    measure_hint = analysis.get("measure_hint") or extract_measure_hint(query)
    sr = analysis.get("sheet_resolution") or {}
    scope = sr.get("scope", "single")
    primary = sr.get("primary_sheet") or filters.get("sheet_name")
    sheet_filter = primary if scope == "single" and primary else None
    result = scan_item_metric(
        _store,
        item_name,
        measure_hint,
        sheet_filter=sheet_filter,
        query=query,
    )
    scan_dict = scan_result_to_dict(result)
    equivalence_groups = group_metric_rows(
        scan_dict.get("rows") or [],
        measure_group=scan_dict.get("measure_group", ""),
    )

    citations = [
        {
            "block_id": h.block_id,
            "sheet_name": h.sheet_name,
            "range": h.range,
            "type": "table",
            "value": h.value,
        }
        for h in result.rows
    ]
    block_ids = list(dict.fromkeys(h.block_id for h in result.rows))

    return {
        "metric_scan_result": scan_dict,
        "metric_equivalence_groups": equivalence_groups,
        "scan_mode": "workbook_metric",
        "block_ids": block_ids,
        "citations": citations,
        "context_blocks": [],
        "cell_evidence": [],
        "resolved_table_rows": [],
    }


def count_blocks(state: AgentState) -> dict[str, Any]:
    plan = state.get("plan") or []
    idx = state.get("plan_index", 0)
    step = plan[idx] if idx < len(plan) else {}
    params = step.get("params") or {}
    analysis = state.get("intent_analysis") or {}
    filters = state.get("filters") or {}

    sr = analysis.get("sheet_resolution") or {}
    sheet_name = (
        params.get("sheet_name")
        or sr.get("primary_sheet")
        or analysis.get("sheet_name")
        or filters.get("sheet_name")
    )
    block_type = params.get("block_type") or analysis.get("block_type")

    if not sheet_name:
        return {
            "structure_summary": {"error": "No sheet specified for count"},
            "needs_clarification": True,
        }

    summary = count_blocks_fn(_store, sheet_name, block_type=block_type)
    citations = [
        {
            "block_id": b["block_id"],
            "sheet_name": b["sheet_name"],
            "range": b.get("range"),
            "type": b.get("type"),
        }
        for b in summary.get("blocks", [])[:20]
    ]
    return {
        "structure_summary": summary,
        "citations": citations,
        "block_ids": [b["block_id"] for b in summary.get("blocks", [])[:20]],
    }


def retrieve_chunks(state: AgentState) -> dict[str, Any]:
    filters = state.get("filters") or {}
    analysis = state.get("intent_analysis") or {}
    plan = state.get("plan") or []
    idx = state.get("plan_index", 0)
    step_params = (plan[idx].get("params") if idx < len(plan) else {}) or {}

    top_k = state.get("top_k") or 6
    sr = analysis.get("sheet_resolution") or {}
    sheet_name = (
        step_params.get("sheet_name")
        or sr.get("primary_sheet")
        or filters.get("sheet_name")
    )
    if sr.get("scope") in ("workbook", "multi") and not step_params.get("sheet_name"):
        sheet_name = None
    block_type = step_params.get("block_type") or filters.get("block_type")
    strict = bool(sheet_name)

    chunks = _retriever.search(
        state["query"],
        top_k=top_k,
        sheet_name=sheet_name,
        block_type=block_type,
        strict_sheet_filter=strict,
    )
    return {
        "retrieved_chunks": chunks,
        "chunk_ids": [c["chunk_id"] for c in chunks],
        "block_ids": list(dict.fromkeys(c["block_id"] for c in chunks if c.get("block_id"))),
    }


def hydrate_blocks(state: AgentState) -> dict[str, Any]:
    context = []
    citations = list(state.get("citations") or [])
    seen_citation_ids = {c.get("block_id") for c in citations}

    for bid in state.get("block_ids") or []:
        block = _store.get_block(bid)
        if not block:
            continue
        context.append(compact_block(block))
        if bid not in seen_citation_ids:
            geom = block.get("geometry") or {}
            citations.append(
                {
                    "block_id": bid,
                    "sheet_name": block.get("sheet_name"),
                    "range": geom.get("range"),
                    "type": block.get("type"),
                }
            )
            seen_citation_ids.add(bid)
    return {"context_blocks": context, "citations": citations}


def fetch_ui_evidence(state: AgentState) -> dict[str, Any]:
    query = state.get("query", "")
    analysis = state.get("intent_analysis") or {}
    goal = analysis.get("goal", state.get("intent", "summary"))
    need_cells = goal == "data" or bool(
        re.search(r"\b[A-Z]{1,3}\d+\b", query) or "cell" in query.lower()
    )
    if not need_cells:
        return {"cell_evidence": [], "resolved_table_rows": []}

    evidence = []
    resolved_rows = []
    total_cells = 0
    max_cells = 50

    for bid in state.get("block_ids") or []:
        block = _store.get_block(bid)
        ui = _store.get_ui_block(bid)
        if block and block.get("table", {}).get("resolved_sample_rows"):
            resolved_rows.append(
                {
                    "block_id": bid,
                    "section_title": block["table"].get("section_title"),
                    "columns": [
                        c.get("name") for c in block["table"].get("columns", [])
                    ],
                    "resolved_sample_rows": block["table"]["resolved_sample_rows"],
                }
            )

        if not ui:
            continue
        runs = ui.get("cell_runs") or []
        if not runs:
            values = _store.get_values_for_block(bid)
            if values:
                runs = [
                    {
                        "r": v["r"],
                        "c": v["c"],
                        "v": v.get("f") or v.get("computed_v"),
                        "f": v.get("f"),
                        "computed_v": v.get("computed_v"),
                    }
                    for v in values[:max_cells]
                ]
        if not runs:
            continue

        enriched = []
        value_index = {
            (v["r"], v["c"]): v.get("computed_v")
            for v in _store.get_values_for_block(bid)
        }
        for run in runs[: max(0, max_cells - total_cells)]:
            entry = dict(run)
            if entry.get("computed_v") is None:
                cv = value_index.get((entry.get("r"), entry.get("c")))
                if cv is not None:
                    entry["computed_v"] = cv
            enriched.append(entry)

        total_cells += len(enriched)
        evidence.append(
            {
                "block_id": bid,
                "range": (ui.get("geometry") or {}).get("range"),
                "cell_runs": enriched,
            }
        )
        if total_cells >= max_cells:
            break

    return {"cell_evidence": evidence, "resolved_table_rows": resolved_rows}


def synthesize_answer(state: AgentState) -> dict[str, Any]:
    plan = state.get("plan") or []
    executed_actions = {e.get("action") for e in (state.get("execution_log") or [])}

    if "count_blocks" in executed_actions:
        summary = state.get("structure_summary") or {}
        if summary.get("count") is not None and not summary.get("error"):
            text = _format_structure_count_answer(summary, state)
            return {"answer": text, "messages": [AIMessage(content=text)]}

    skipped_metric = [
        e
        for e in (state.get("execution_log") or [])
        if e.get("action") == "scan_metric" and e.get("status") == "skipped"
    ]
    if skipped_metric and not state.get("metric_scan_result"):
        item = resolve_item_query(
            state["query"],
            state.get("intent_analysis"),
            sheet_names=_store.sheet_names if _store else None,
        )
        hint = (state.get("intent_analysis") or {}).get("measure_hint") or ""
        text = (
            "Could not run an inventory metric scan: no product SKU was identified in your question."
        )
        if not item:
            text += (
                " Try phrasing like: "
                "`Current inventory of <SKU> on Dashboard` or "
                "`Current inventory of <SKU> in sheet 2-10`."
            )
        elif hint:
            text += f" (Detected measure: {hint}.)"
        return {"answer": text, "messages": [AIMessage(content=text)]}

    metric_scan = state.get("metric_scan_result")
    if "scan_metric" in executed_actions and metric_scan and (
        metric_scan.get("rows") or metric_scan.get("error")
    ):
        metric_with_equiv = {
            **metric_scan,
            "equivalence_groups": state.get("metric_equivalence_groups") or [],
        }
        text = _format_metric_scan_answer(metric_with_equiv)
        return {"answer": text, "messages": [AIMessage(content=text)]}

    payload = {
        "query": state["query"],
        "intent": state.get("intent"),
        "intent_analysis": state.get("intent_analysis"),
        "sheet_resolution": state.get("sheet_resolution")
        or (state.get("intent_analysis") or {}).get("sheet_resolution"),
        "plan": plan,
        "execution_log": state.get("execution_log") or [],
        "structure_summary": state.get("structure_summary"),
        "blocks": state.get("context_blocks") or [],
        "cell_evidence": state.get("cell_evidence") or [],
        "resolved_table_rows": state.get("resolved_table_rows") or [],
        "workbook": _store.workbook_meta,
    }

    llm = get_chat_llm("answer")
    resp = llm.invoke(
        [
            SystemMessage(
                content=(
                    "You are a spreadsheet analyst. Answer ONLY from the provided JSON context. "
                    "If structure_summary has a count, state that number clearly for structure questions. "
                    "Always cite sheet_name, Excel range, and block_id when referencing structure. "
                    "For value questions, answer with computed_v or resolved_sample_rows when present. "
                    "Never invent blocks, sheets, or numbers."
                )
            ),
            HumanMessage(content=json.dumps(payload, default=str)),
        ]
    )
    content = resp.content
    if isinstance(content, list):
        content = "".join(b.get("text", "") for b in content if isinstance(b, dict))

    text = content if isinstance(content, str) else str(content)
    return {"answer": text, "messages": [AIMessage(content=text)]}


def _format_structure_count_answer(summary: dict[str, Any], state: AgentState) -> str:
    sheet = summary.get("sheet_name", "?")
    count = summary.get("count", 0)
    block_type = summary.get("block_type_filter")
    type_label = block_type or "block"
    lines = [
        f"There are **{count}** `{type_label}` block(s) on sheet **{sheet}**.",
    ]
    by_type = summary.get("counts_by_type") or {}
    if by_type and not block_type:
        breakdown = ", ".join(f"{k}: {v}" for k, v in sorted(by_type.items()))
        lines.append(f"\nBreakdown by type: {breakdown}.")

    blocks = summary.get("blocks") or []
    if blocks:
        lines.append("\nExamples:")
        for b in blocks[:8]:
            lines.append(
                f"- `{b.get('type')}` {b.get('range')} (block_id: {b.get('block_id')})"
            )
    return "\n".join(lines)


def _format_metric_scan_answer(scan: dict[str, Any]) -> str:
    item = scan.get("item_query", "item")

    if scan.get("error"):
        lines = [scan["error"]]
        if scan.get("suggestion"):
            lines.append(f"\n{scan['suggestion']}")
        return "\n".join(lines)

    if scan.get("ambiguous"):
        return scan.get("error") or (
            f"Please clarify which metric you want for **{item}** "
            "(e.g. starting inventory, units on hand, inv turn)."
        )

    groups = scan.get("equivalence_groups") or []
    equiv_summary = format_equivalence_summary(groups)

    lines = [f"**{item}** — matched measure group: `{scan.get('measure_group')}`\n"]
    if equiv_summary:
        lines.append(equiv_summary)
        lines.append("")
    lines.append("| Sheet | Value | Block | Range |")
    lines.append("|-------|------:|-------|-------|")
    for row in scan.get("rows", []):
        lines.append(
            f"| {row['sheet_name']} | {row['value']} | {row['block_id']} | {row['range']} |"
        )
    lines.append(f"\n**Grand total across {len(scan.get('rows', []))} sheet(s): {scan.get('total')}**")
    skipped = scan.get("skipped_count", 0)
    if skipped:
        lines.append(f"\n({skipped} block(s) skipped — no matching headers or item row.)")
    return "\n".join(lines)


def ask_clarification(state: AgentState) -> dict[str, Any]:
    sheets = _store.sheet_names[:15]
    names = ", ".join(sheets)
    if len(_store.sheet_names) > 15:
        names += f", ... ({len(_store.sheet_names)} total)"
    answer = (
        f"Your question could apply to multiple sheets. "
        f"Please specify a sheet name. Available sheets include: {names}"
    )
    log = list(state.get("execution_log") or [])
    log.append({"action": "clarify", "status": "completed", "summary": "Asked for sheet"})
    return {"answer": answer, "citations": [], "execution_log": log}
