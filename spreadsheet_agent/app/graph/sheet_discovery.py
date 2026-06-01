"""Unified sheet resolution from catalog, query patterns, retrieval, and metric probes."""

from __future__ import annotations

import logging
import re
from typing import Any

from spreadsheet_agent.app.graph.plan_rules import infer_block_type_from_query
from spreadsheet_agent.app.graph.query_extract import (
    extract_item_name,
    extract_measure_hint,
    is_structure_count_query,
)
from spreadsheet_agent.app.graph.sheet_resolve import resolve_sheet_name
from spreadsheet_agent.app.metrics.metric_probe import probe_metric_sheets

logger = logging.getLogger(__name__)

_AMBIGUOUS_MARGIN = 0.08
_RETRIEVAL_PROBE_K = 48


def resolve_sheet_resolution(
    state: dict[str, Any],
    store: Any,
    retriever: Any,
    catalog: dict[str, Any],
) -> dict[str, Any]:
    query = state["query"]
    intent_analysis = dict(state.get("intent_analysis") or {})
    filters = dict(state.get("filters") or {})
    goal = intent_analysis.get("goal", "summary")
    cli_sheet = filters.get("sheet_name")

    explicit = resolve_sheet_name(query, store.sheet_names, cli_sheet=cli_sheet)
    candidates: list[dict[str, Any]] = []
    discovery_method = "catalog"

    if explicit and explicit.confidence >= 0.95:
        candidates = [
            {
                "sheet_name": explicit.sheet_name,
                "score": explicit.confidence,
                "reason": explicit.source,
                "signals": {},
            }
        ]
        discovery_method = explicit.source
        resolution = _finalize_resolution(
            scope="single",
            primary=explicit.sheet_name,
            candidates=candidates,
            method=discovery_method,
            goal=goal,
            query=query,
        )
    elif goal == "workbook_metric":
        item = intent_analysis.get("item_query") or extract_item_name(
            query, sheet_names=store.sheet_names
        )
        resolution = _resolve_workbook_metric(
            store, query, item, intent_analysis, explicit
        )
    elif is_structure_count_query(query):
        resolution = _resolve_structure_count(
            store, retriever, catalog, query, intent_analysis, explicit
        )
    else:
        resolution = _resolve_content_search(
            store, retriever, catalog, query, intent_analysis, explicit
        )

    primary = resolution.get("primary_sheet")
    if primary:
        filters["sheet_name"] = primary
        intent_analysis["sheet_name"] = primary

    intent_analysis["sheet_resolution"] = resolution
    needs_clarification = resolution.get("scope") == "clarify" or intent_analysis.get(
        "needs_clarification", False
    )
    if resolution.get("scope") == "clarify":
        intent_analysis["goal"] = "clarify"
        needs_clarification = True

    intent = intent_analysis.get("goal", "summary")
    if intent == "structure_count":
        intent = "structure"
    if intent == "workbook_metric":
        intent = "workbook_metric"
    if needs_clarification:
        intent = "clarify"

    item = extract_item_name(query, sheet_names=store.sheet_names)
    if item:
        intent_analysis["item_query"] = item
        if not intent_analysis.get("measure_hint"):
            intent_analysis["measure_hint"] = extract_measure_hint(query)

    return {
        "intent": intent,
        "intent_analysis": intent_analysis,
        "sheet_resolution": resolution,
        "filters": filters,
        "needs_clarification": needs_clarification,
    }


def _finalize_resolution(
    *,
    scope: str,
    primary: str | None,
    candidates: list[dict[str, Any]],
    method: str,
    goal: str,
    query: str,
) -> dict[str, Any]:
    ranked = _rank_candidates(candidates)
    if scope != "clarify" and not primary and ranked:
        if scope == "workbook":
            primary = None
        elif len(ranked) == 1 or (
            len(ranked) > 1
            and ranked[0]["score"] - ranked[1]["score"] > _AMBIGUOUS_MARGIN
        ):
            primary = ranked[0]["sheet_name"]
            scope = "single"
        elif goal in ("navigation", "summary", "structure") and len(ranked) > 1:
            scope = "multi"
            primary = ranked[0]["sheet_name"]
        elif is_structure_count_query(query) and ranked:
            if _ambiguous_top_two(ranked):
                scope = "clarify"
            else:
                primary = ranked[0]["sheet_name"]
                scope = "single"

    if scope == "workbook":
        primary = primary or (ranked[0]["sheet_name"] if len(ranked) == 1 else None)

    return {
        "scope": scope,
        "primary_sheet": primary,
        "candidate_sheets": ranked[:25],
        "discovery_method": method,
    }


def _rank_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for c in candidates:
        name = c["sheet_name"]
        if name not in merged or c["score"] > merged[name]["score"]:
            merged[name] = dict(c)
        elif name in merged:
            merged[name]["score"] = max(merged[name]["score"], c["score"])
            reasons = merged[name].get("reason", "")
            if c.get("reason") and c["reason"] not in reasons:
                merged[name]["reason"] = f"{reasons}+{c['reason']}"
    return sorted(merged.values(), key=lambda x: -x["score"])


def _ambiguous_top_two(ranked: list[dict[str, Any]]) -> bool:
    if len(ranked) < 2:
        return False
    return ranked[0]["score"] - ranked[1]["score"] < _AMBIGUOUS_MARGIN


def _resolve_workbook_metric(
    store: Any,
    query: str,
    item: str | None,
    intent_analysis: dict[str, Any],
    explicit: Any,
) -> dict[str, Any]:
    if explicit and explicit.confidence >= 0.95:
        return _finalize_resolution(
            scope="single",
            primary=explicit.sheet_name,
            candidates=[
                {
                    "sheet_name": explicit.sheet_name,
                    "score": explicit.confidence,
                    "reason": explicit.source,
                    "signals": {},
                }
            ],
            method=explicit.source,
            goal="workbook_metric",
            query=query,
        )

    measure_hint = intent_analysis.get("measure_hint") or ""
    probed = probe_metric_sheets(store, item or "", query) if item else []

    if len(probed) > 1:
        return _finalize_resolution(
            scope="workbook",
            primary=None,
            candidates=probed,
            method="metric_probe",
            goal="workbook_metric",
            query=query,
        )
    if len(probed) == 1:
        return _finalize_resolution(
            scope="single",
            primary=probed[0]["sheet_name"],
            candidates=probed,
            method="metric_probe",
            goal="workbook_metric",
            query=query,
        )

    return _finalize_resolution(
        scope="workbook",
        primary=None,
        candidates=[],
        method="metric_probe",
        goal="workbook_metric",
        query=query,
    )


def _resolve_structure_count(
    store: Any,
    retriever: Any,
    catalog: dict[str, Any],
    query: str,
    intent_analysis: dict[str, Any],
    explicit: Any,
) -> dict[str, Any]:
    if explicit and explicit.confidence >= 0.95:
        return _finalize_resolution(
            scope="single",
            primary=explicit.sheet_name,
            candidates=[
                {
                    "sheet_name": explicit.sheet_name,
                    "score": explicit.confidence,
                    "reason": explicit.source,
                    "signals": {},
                }
            ],
            method=explicit.source,
            goal="structure_count",
            query=query,
        )

    block_type = intent_analysis.get("block_type") or infer_block_type_from_query(query)
    candidates = _catalog_structure_candidates(catalog, block_type, query)
    candidates.extend(_retrieval_sheet_votes(retriever, query))
    ranked = _rank_candidates(candidates)
    ambiguous = _ambiguous_top_two(ranked)

    return _finalize_resolution(
        scope="clarify" if ambiguous else "single",
        primary=ranked[0]["sheet_name"] if ranked and not ambiguous else None,
        candidates=candidates,
        method="catalog+content_search",
        goal="structure_count",
        query=query,
    )


def _resolve_content_search(
    store: Any,
    retriever: Any,
    catalog: dict[str, Any],
    query: str,
    intent_analysis: dict[str, Any],
    explicit: Any,
) -> dict[str, Any]:
    if explicit and explicit.confidence >= 0.95:
        return _finalize_resolution(
            scope="single",
            primary=explicit.sheet_name,
            candidates=[
                {
                    "sheet_name": explicit.sheet_name,
                    "score": explicit.confidence,
                    "reason": explicit.source,
                    "signals": {},
                }
            ],
            method=explicit.source,
            goal=intent_analysis.get("goal", "summary"),
            query=query,
        )

    candidates = _catalog_token_candidates(catalog, query)
    candidates.extend(_retrieval_sheet_votes(retriever, query))

    ranked = _rank_candidates(candidates)
    scope = "multi" if len(ranked) > 1 else "single"
    primary = ranked[0]["sheet_name"] if ranked else None

    return _finalize_resolution(
        scope=scope,
        primary=primary,
        candidates=candidates,
        method="content_search",
        goal=intent_analysis.get("goal", "summary"),
        query=query,
    )


def _catalog_structure_candidates(
    catalog: dict[str, Any],
    block_type: str | None,
    query: str,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    type_key = block_type or "table"
    tokens = _query_tokens(query)

    for name, meta in (catalog.get("sheets") or {}).items():
        counts = meta.get("block_counts_by_type") or {}
        count = counts.get(type_key, 0)
        if count == 0:
            continue
        score = min(1.0, 0.3 + count * 0.05)
        score += _token_overlap_score(tokens, meta) * 0.4
        results.append(
            {
                "sheet_name": name,
                "score": score,
                "reason": "catalog_structure",
                "signals": {"block_count": count, "block_type": type_key},
            }
        )
    return results


def _catalog_token_candidates(
    catalog: dict[str, Any],
    query: str,
) -> list[dict[str, Any]]:
    tokens = _query_tokens(query)
    results: list[dict[str, Any]] = []
    for name, meta in (catalog.get("sheets") or {}).items():
        overlap = _token_overlap_score(tokens, meta)
        if overlap <= 0:
            continue
        results.append(
            {
                "sheet_name": name,
                "score": 0.4 + overlap * 0.6,
                "reason": "catalog_tokens",
                "signals": {"token_overlap": overlap},
            }
        )
    return results


def _retrieval_sheet_votes(retriever: Any, query: str) -> list[dict[str, Any]]:
    if retriever is None:
        return []
    try:
        hits = retriever.index.search(
            query,
            top_k=6,
            candidate_k=_RETRIEVAL_PROBE_K,
        )
    except Exception as e:
        logger.debug("Retrieval sheet votes failed: %s", e)
        return []

    votes: dict[str, dict[str, Any]] = {}
    for cid, score, _text in hits:
        chunk = next(
            (c for c in retriever.store.chunks if c["chunk_id"] == cid),
            None,
        )
        if not chunk:
            continue
        sheet = chunk.get("sheet_name", "")
        if not sheet:
            continue
        if sheet not in votes:
            votes[sheet] = {"sheet_name": sheet, "score": 0.0, "votes": 0, "max_score": 0.0}
        votes[sheet]["votes"] += 1
        votes[sheet]["max_score"] = max(votes[sheet]["max_score"], score)

    results: list[dict[str, Any]] = []
    for sheet, data in votes.items():
        combined = data["votes"] * 0.15 + data["max_score"] * 0.85
        results.append(
            {
                "sheet_name": sheet,
                "score": min(1.0, combined),
                "reason": "retrieval_votes",
                "signals": {"votes": data["votes"], "max_score": data["max_score"]},
            }
        )
    return results


def _query_tokens(query: str) -> set[str]:
    return {
        t.lower()
        for t in re.findall(r"[A-Za-z][A-Za-z0-9]+", query)
        if len(t) >= 3 and t.lower() not in ("the", "how", "many", "what", "where", "sheet")
    }


def _token_overlap_score(tokens: set[str], meta: dict[str, Any]) -> float:
    if not tokens:
        return 0.0
    haystack = " ".join(
        [
            " ".join(meta.get("sample_headers") or []),
            " ".join(meta.get("domains") or []),
            " ".join(meta.get("retrieval_snippets") or []),
        ]
    ).lower()
    if not haystack:
        return 0.0
    hits = sum(1 for t in tokens if t in haystack)
    return hits / max(len(tokens), 1)
