"""Extract item names and metric hints from natural language queries."""

from __future__ import annotations

import re
from typing import Optional

from spreadsheet_agent.app.metrics.measure_resolver import resolve_measure_from_query

_ITEM_PATTERNS = [
    re.compile(
        r"(?:for|of)\s+(.+?)\s+(?:in|on)\s+sheet\b",
        re.I,
    ),
    re.compile(
        r"(?:for|of)\s+(.+?)\s+(?:in|on)\s+(?:sheet\s+)?(.+?)\s*$",
        re.I,
    ),
    re.compile(
        r"(?:for|of)\s+(.+?)\s*$",
        re.I,
    ),
]

_IN_ON_TRAILING = re.compile(r"\s+(?:in|on)\s+(?:sheet\s+)?(.+)$", re.I)

_METRIC_LEADING = re.compile(
    r"^(?:what\s+is\s+(?:the\s+)?)?(?:total\s+)?"
    r"(?:current\s+)?(?:inventory|inv\.?|on\s+hand(?:\s+in\s+units)?|stock\s+level)"
    r"\s+(?:of\s+)?",
    re.I,
)

_SKU_TOKEN_RE = re.compile(
    r"\b((?:[A-Z][A-Z0-9./-]*)(?:\s+(?:[A-Z0-9][A-Z0-9./-]*)){2,}[A-Z0-9./-]*)\b"
)

_EXPLICIT_METRIC_KEYWORDS = (
    "starting inv",
    "starting inventory",
    "beginning inventory",
    "inv turn",
    "inventory turn",
    "on hand",
    "units on hand",
    "current inv",
    "current on hand",
    "current inventory",
    "decimal cases",
    "cases on hand",
    "stock level",
)

_QUANTITY_KEYWORDS = ("how many", "how much")

_STRUCTURE_COUNT_OBJECTS = (
    "table",
    "tables",
    "block",
    "blocks",
    "timeline",
    "timelines",
    "kpi",
    "kpis",
    "sheet",
    "sheets",
    "row",
    "rows",
    "column",
    "columns",
)

_QUESTION_WORDS = re.compile(
    r"\b(how|what|which|where|when|why|many|much|there|are|is|the)\b",
    re.I,
)


def strip_trailing_sheet_suffix(
    item: str,
    sheet_names: list[str] | None = None,
) -> str:
    """Remove trailing ``in/on <sheet>`` when the suffix is a sheet name, not part of the SKU."""
    text = item.strip()
    m = _IN_ON_TRAILING.search(text)
    if not m:
        return text
    suffix = m.group(1).strip()
    prefix = text[: m.start()].strip()
    if not prefix:
        return text
    if sheet_names:
        catalog = {name.lower(): name for name in sheet_names}
        if suffix.lower() in catalog:
            return prefix
    if _looks_like_sheet_name_suffix(suffix):
        return prefix
    return text


def _looks_like_sheet_name_suffix(suffix: str) -> bool:
    if not suffix or len(suffix) > 48:
        return False
    words = suffix.split()
    if len(words) > 6:
        return False
    lower = suffix.lower()
    if any(w in lower for w in _STRUCTURE_COUNT_OBJECTS):
        return False
    # Long mixed alphanumeric tails are usually SKU fragments, not sheet titles.
    if len(words) >= 3 and re.search(r"\d", suffix):
        return False
    return True


def is_structure_count_query(query: str) -> bool:
    q = query.lower()
    if not any(k in q for k in _QUANTITY_KEYWORDS):
        return False
    return any(obj in q for obj in _STRUCTURE_COUNT_OBJECTS)


def looks_like_product_item(
    item: str,
    *,
    sheet_names: list[str] | None = None,
) -> bool:
    """True when text looks like a SKU/product, not a full question phrase."""
    if not item:
        return False
    normalized = strip_trailing_sheet_suffix(item.strip(), sheet_names)
    if len(normalized) < 4:
        return False
    lower = normalized.lower()
    if _QUESTION_WORDS.search(lower) and len(lower.split()) > 4:
        return False
    if is_structure_count_query(normalized):
        return False
    if any(w in lower for w in _STRUCTURE_COUNT_OBJECTS):
        return False
    return True


def _finalize_item(
    raw: str,
    sheet_names: list[str] | None = None,
) -> Optional[str]:
    item = strip_trailing_sheet_suffix(raw.strip().strip("\"'"), sheet_names)
    if item and len(item) >= 4 and looks_like_product_item(item, sheet_names=sheet_names):
        return item
    return None


def extract_item_name(
    query: str,
    sheet_names: list[str] | None = None,
) -> Optional[str]:
    cleaned = query.strip().strip("?")

    for pattern in _ITEM_PATTERNS[:2]:
        m = pattern.search(cleaned)
        if m:
            item = _finalize_item(m.group(1), sheet_names)
            if item:
                return item

    m = _ITEM_PATTERNS[2].search(cleaned)
    if m:
        item = _finalize_item(m.group(1), sheet_names)
        if item:
            return item

    remainder = _METRIC_LEADING.sub("", cleaned).strip()
    if remainder and remainder != cleaned:
        item = _finalize_item(remainder, sheet_names)
        if item:
            return item

    sku_candidates = _SKU_TOKEN_RE.findall(cleaned)
    if sku_candidates:
        normalized = [
            c.strip()
            for c in sku_candidates
            if looks_like_product_item(c.strip(), sheet_names=sheet_names)
        ]
        if normalized:
            return max(normalized, key=len)

    return None


def extract_measure_hint(query: str) -> str:
    return resolve_measure_from_query(query).measure_hint


def sheet_names_from_intent(intent_analysis: dict | None) -> list[str] | None:
    if not intent_analysis:
        return None
    sr = intent_analysis.get("sheet_resolution") or {}
    names = [c["sheet_name"] for c in sr.get("candidate_sheets") or [] if c.get("sheet_name")]
    primary = sr.get("primary_sheet") or intent_analysis.get("sheet_name")
    if primary and primary not in names:
        names.append(primary)
    return names or None


def resolve_item_query(
    query: str,
    intent_analysis: dict | None = None,
    *,
    sheet_names: list[str] | None = None,
) -> str | None:
    names = sheet_names or sheet_names_from_intent(intent_analysis)
    if intent_analysis and intent_analysis.get("item_query"):
        item = intent_analysis["item_query"]
        if looks_like_product_item(item, sheet_names=names):
            return item
    return extract_item_name(query, sheet_names=names)


def is_workbook_metric_query(
    query: str,
    sheet_names: list[str] | None = None,
) -> bool:
    q = query.lower()
    if is_structure_count_query(query):
        return False
    if any(w in q for w in ("where", "locate", "which sheet", "structure", "schema")):
        return False
    item = extract_item_name(query, sheet_names=sheet_names)
    if item is None:
        return False

    resolution = resolve_measure_from_query(query)
    if resolution.ambiguous:
        return True
    if resolution.measure_group:
        return True
    if any(k in q for k in _EXPLICIT_METRIC_KEYWORDS):
        return True
    if any(k in q for k in _QUANTITY_KEYWORDS):
        return any(k in q for k in _EXPLICIT_METRIC_KEYWORDS) or looks_like_product_item(
            item, sheet_names=sheet_names
        )
    return False
