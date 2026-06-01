"""Deterministic measure-group resolution from natural language queries."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from spreadsheet_agent.app.metrics.column_aliases import (
    MEASURE_GROUPS,
    normalize_measure_header,
)

MIN_SCORE = 75
MIN_MARGIN = 10

_MEASURE_PHRASES: list[tuple[str, list[str]]] = [
    (
        "starting_inventory",
        [
            "starting inventory",
            "starting inv.",
            "starting inv",
            "beginning inventory",
        ],
    ),
    (
        "inv_turn",
        [
            "inventory turn",
            "inv turn",
            "inv. turn",
        ],
    ),
    (
        "on_hand_units",
        [
            "units on hand",
            "current on hand in units",
            "current on hand",
            "on hand in units",
            "on hand units",
            "current inventory",
            "current inv.",
            "current inv",
            "stock level",
        ],
    ),
    (
        "on_hand_cases",
        [
            "decimal cases",
            "cases on hand",
            "on hand decimal cases",
        ],
    ),
]

_QUANTITY_PHRASES = ("how many", "how much")


@dataclass(frozen=True)
class MeasureResolution:
    measure_group: str | None
    measure_hint: str
    ambiguous: bool = False
    scores: dict[str, int] | None = None


def _normalize_query(text: str) -> str:
    return " ".join(text.lower().strip().split())


def _phrase_score(query: str, phrase: str) -> int:
    q = _normalize_query(query)
    p = _normalize_query(phrase)
    if p in q:
        return 100
    return fuzz.partial_ratio(q, p)


def _hint_for_group(query: str, group: str) -> str:
    for g, phrases in _MEASURE_PHRASES:
        if g != group:
            continue
        q = _normalize_query(query)
        for phrase in phrases:
            if phrase in q:
                return phrase
        return phrases[0]
    return "units on hand"


def resolve_measure_from_query(query: str) -> MeasureResolution:
    q = _normalize_query(query)
    scores: dict[str, int] = {}

    for group, phrases in _MEASURE_PHRASES:
        best = max((_phrase_score(q, phrase) for phrase in phrases), default=0)
        if best:
            scores[group] = best

    if not scores:
        if any(p in q for p in _QUANTITY_PHRASES):
            return MeasureResolution(
                measure_group="on_hand_units",
                measure_hint="units on hand",
                scores={},
            )
        if re.search(r"\binventory\b", q):
            return MeasureResolution(
                measure_group=None,
                measure_hint="inventory",
                ambiguous=True,
                scores={},
            )
        return MeasureResolution(
            measure_group="on_hand_units",
            measure_hint="units on hand",
            scores={},
        )

    explicit_phrase = any(
        phrase in q for _, phrases in _MEASURE_PHRASES for phrase in phrases
    )
    if re.search(r"\binventory\b", q) and not explicit_phrase:
        return MeasureResolution(
            measure_group=None,
            measure_hint="inventory",
            ambiguous=True,
            scores=scores,
        )

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_group, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0

    if best_score < MIN_SCORE or best_score - second_score < MIN_MARGIN:
        if re.search(r"\binventory\b", q):
            return MeasureResolution(
                measure_group=None,
                measure_hint="inventory",
                ambiguous=True,
                scores=scores,
            )
        return MeasureResolution(
            measure_group="on_hand_units",
            measure_hint="units on hand",
            scores=scores,
        )

    return MeasureResolution(
        measure_group=best_group,
        measure_hint=_hint_for_group(query, best_group),
        ambiguous=False,
        scores=scores,
    )


def measure_group_for_query(query: str) -> str:
    resolution = resolve_measure_from_query(query)
    if resolution.measure_group:
        return resolution.measure_group
    return "on_hand_units"


def score_query_against_group(query: str, group: str) -> int:
    aliases = MEASURE_GROUPS.get(group, [])
    if not aliases:
        return 0
    q = _normalize_query(query)
    return max((fuzz.token_set_ratio(q, alias) for alias in aliases), default=0)


def score_header_against_group(header_text: str, group: str) -> int:
    aliases = MEASURE_GROUPS.get(group, [])
    if not aliases:
        return 0
    norm = normalize_measure_header(header_text)
    return max((fuzz.token_set_ratio(norm, alias) for alias in aliases), default=0)


def header_conflicts_with_query(header_text: str, query: str, group: str) -> bool:
    q = _normalize_query(query)
    header = normalize_measure_header(header_text)
    if "starting" in q or group == "starting_inventory":
        on_hand_aliases = MEASURE_GROUPS.get("on_hand_units", [])
        if group == "starting_inventory" and any(
            fuzz.token_set_ratio(header, alias) >= 85 for alias in on_hand_aliases
        ):
            return True
    if group == "on_hand_units" and "starting" in header:
        return True
    return False
