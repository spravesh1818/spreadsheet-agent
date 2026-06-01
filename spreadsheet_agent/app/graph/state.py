from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list[Any], add_messages]
    query: str
    top_k: int
    intent: str
    intent_analysis: dict[str, Any]
    plan: list[dict[str, Any]]
    plan_index: int
    execution_log: list[dict[str, Any]]
    structure_summary: dict[str, Any]
    filters: dict[str, Any]
    chunk_ids: list[str]
    block_ids: list[str]
    retrieved_chunks: list[dict[str, Any]]
    context_blocks: list[dict[str, Any]]
    cell_evidence: list[dict[str, Any]]
    resolved_table_rows: list[dict[str, Any]]
    metric_scan_result: dict[str, Any]
    metric_equivalence_groups: list[dict[str, Any]]
    sheet_resolution: dict[str, Any]
    scan_mode: str
    answer: str
    citations: list[dict[str, Any]]
    needs_clarification: bool
