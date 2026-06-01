import logging
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from spreadsheet_agent.app.graph import nodes
from spreadsheet_agent.app.graph.orchestrator import advance_plan, orchestrator_route
from spreadsheet_agent.app.graph.query_extract import resolve_item_query
from spreadsheet_agent.app.graph.state import AgentState
from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.index.chroma_index import ChromaIndex
from spreadsheet_agent.app.index.retriever import Retriever
from spreadsheet_agent.app.index.sheet_catalog import load_or_build_catalog

logger = logging.getLogger(__name__)

_graph = None
_store: ArtifactStore | None = None
_retriever: Retriever | None = None


def init_artifacts(artifacts_dir: Path, rebuild_index: bool = False) -> tuple[ArtifactStore, Retriever]:
    global _store, _retriever, _graph
    _store = ArtifactStore(artifacts_dir)
    index = ChromaIndex(_store)
    index.build(force=rebuild_index)
    _retriever = Retriever(_store, index)
    catalog = load_or_build_catalog(_store)
    nodes.configure(_store, _retriever, catalog)
    _graph = None
    return _store, _retriever


def build_query_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("analyze_intent", nodes.analyze_intent)
    workflow.add_node("resolve_sheets", nodes.resolve_sheets)
    workflow.add_node("create_plan", nodes.create_plan)
    workflow.add_node("orchestrator", _orchestrator_passthrough)
    workflow.add_node("advance_plan", advance_plan)
    workflow.add_node("count_blocks", nodes.count_blocks)
    workflow.add_node("retrieve_chunks", nodes.retrieve_chunks)
    workflow.add_node("hydrate_blocks", nodes.hydrate_blocks)
    workflow.add_node("fetch_ui_evidence", nodes.fetch_ui_evidence)
    workflow.add_node("scan_workbook_metrics", nodes.scan_workbook_metrics)
    workflow.add_node("synthesize_answer", nodes.synthesize_answer)
    workflow.add_node("ask_clarification", nodes.ask_clarification)

    workflow.add_edge(START, "analyze_intent")
    workflow.add_edge("analyze_intent", "resolve_sheets")
    workflow.add_edge("resolve_sheets", "create_plan")
    workflow.add_edge("create_plan", "orchestrator")

    workflow.add_conditional_edges(
        "orchestrator",
        orchestrator_route,
        {
            "ask_clarification": "ask_clarification",
            "count_blocks": "count_blocks",
            "retrieve_chunks": "retrieve_chunks",
            "hydrate_blocks": "hydrate_blocks",
            "fetch_ui_evidence": "fetch_ui_evidence",
            "scan_workbook_metrics": "scan_workbook_metrics",
            "synthesize_answer": "synthesize_answer",
        },
    )

    for step_node in (
        "count_blocks",
        "retrieve_chunks",
        "hydrate_blocks",
        "fetch_ui_evidence",
        "scan_workbook_metrics",
    ):
        workflow.add_edge(step_node, "advance_plan")

    workflow.add_edge("advance_plan", "orchestrator")
    workflow.add_edge("synthesize_answer", END)
    workflow.add_edge("ask_clarification", END)

    return workflow.compile()


def _orchestrator_passthrough(state: AgentState) -> dict[str, Any]:
    """Routing-only node; skip invalid plan steps before dispatch."""
    plan = state.get("plan") or []
    idx = state.get("plan_index", 0)
    log = list(state.get("execution_log") or [])
    new_idx = idx

    while new_idx < len(plan):
        action = plan[new_idx].get("action")
        if action == "scan_metric":
            analysis = state.get("intent_analysis") or {}
            item = resolve_item_query(state.get("query", ""), analysis)
            from spreadsheet_agent.app.graph.query_extract import looks_like_product_item

            if not item or not looks_like_product_item(item):
                if not any(
                    e.get("action") == "scan_metric" and e.get("status") == "skipped"
                    for e in log
                ):
                    log.append(
                        {
                            "action": "scan_metric",
                            "status": "skipped",
                            "summary": "No valid product SKU for metric scan",
                        }
                    )
                new_idx += 1
                continue
        break

    if new_idx != idx or len(log) != len(state.get("execution_log") or []):
        return {"plan_index": new_idx, "execution_log": log}
    return {}


def get_store() -> ArtifactStore | None:
    return _store


def get_retriever() -> Retriever | None:
    return _retriever


def get_graph():
    global _graph
    if _graph is None:
        if _store is None or _retriever is None:
            raise RuntimeError("Call init_artifacts() before get_graph()")
        _graph = build_query_graph()
    return _graph


def run_query(
    query: str,
    *,
    sheet: str | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    graph = get_graph()
    initial: AgentState = {
        "query": query,
        "messages": [],
        "top_k": top_k,
        "plan_index": 0,
        "execution_log": [],
    }
    if sheet:
        initial["filters"] = {"sheet_name": sheet}

    final = graph.invoke(initial)
    return {
        "answer": final.get("answer", ""),
        "citations": final.get("citations", []),
        "blocks_used": final.get("block_ids", []),
        "intent": final.get("intent"),
        "plan": final.get("plan"),
        "execution_log": final.get("execution_log"),
        "sheet_resolution": (
            final.get("sheet_resolution")
            or (final.get("intent_analysis") or {}).get("sheet_resolution")
        ),
        "retrieved_chunks": [
            {"chunk_id": c.get("chunk_id"), "score": c.get("score")}
            for c in (final.get("retrieved_chunks") or [])
        ],
    }
