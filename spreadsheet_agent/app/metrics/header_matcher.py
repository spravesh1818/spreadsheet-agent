"""Fuzzy header matching against column alias groups."""

from __future__ import annotations

from rapidfuzz import fuzz

from spreadsheet_agent.app.metrics.column_aliases import (
    ITEM_COLUMN_ALIASES,
    MEASURE_GROUPS,
    normalize_measure_header,
)
from spreadsheet_agent.app.metrics.measure_resolver import (
    header_conflicts_with_query,
    measure_group_for_query,
    score_header_against_group,
)

MATCH_THRESHOLD = 85


def _normalize(text: str) -> str:
    return " ".join(text.lower().strip().split())


def _best_alias_score(name: str, aliases: list[str]) -> int:
    norm = normalize_measure_header(name)
    return max((fuzz.token_set_ratio(norm, alias) for alias in aliases), default=0)


def match_measure_column(
    query: str,
    column_names: list[str],
    *,
    measure_group: str | None = None,
) -> str | None:
    group = measure_group or measure_group_for_query(query)
    aliases = MEASURE_GROUPS.get(group, [])
    if not aliases:
        return None

    best_name: str | None = None
    best_score = 0
    for name in column_names:
        if not name or name.startswith("col_"):
            continue
        if header_conflicts_with_query(name, query, group):
            continue
        score = _best_alias_score(name, aliases)
        if score > best_score:
            best_score = score
            best_name = name
    if best_score >= MATCH_THRESHOLD:
        return best_name
    return None


def match_item_column(column_names: list[str]) -> str | None:
    best_name: str | None = None
    best_score = 0
    for name in column_names:
        if not name or name.startswith("col_"):
            continue
        score = _best_alias_score(name, ITEM_COLUMN_ALIASES)
        if score > best_score:
            best_score = score
            best_name = name
    if best_score >= MATCH_THRESHOLD:
        return best_name
    return None


def score_measure_header(
    header_text: str,
    query: str,
    *,
    measure_group: str | None = None,
) -> int:
    group = measure_group or measure_group_for_query(query)
    if header_conflicts_with_query(header_text, query, group):
        return 0
    return score_header_against_group(header_text, group)


def score_item_header(header_text: str) -> int:
    return _best_alias_score(header_text, ITEM_COLUMN_ALIASES)


def resolve_measure_column_from_headers(
    query: str,
    headers: list[tuple[int, str]],
    *,
    measure_group: str | None = None,
) -> tuple[int, str, int] | None:
    """Return (col, header_text, score) for best matching measure column."""
    group = measure_group or measure_group_for_query(query)
    best: tuple[int, str, int] | None = None
    for col, text in headers:
        if not text or not isinstance(text, str):
            continue
        score = score_measure_header(text, query, measure_group=group)
        if score >= MATCH_THRESHOLD and (best is None or score > best[2]):
            best = (col, text, score)
    return best


def list_measure_headers_on_sheet(
    headers: list[tuple[int, str]],
) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for _, text in headers:
        if isinstance(text, str) and text.strip() and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def detect_on_hand_column(headers: list[tuple[int, str]]) -> str | None:
    matched = resolve_measure_column_from_headers(
        "units on hand",
        headers,
        measure_group="on_hand_units",
    )
    return matched[1] if matched else None
