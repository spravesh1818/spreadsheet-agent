"""Resolve explicit sheet names from queries and CLI filters."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class SheetMatch:
    sheet_name: str
    confidence: float
    source: str


_SHEET_PATTERNS = [
    re.compile(r'\bon\s+sheet\s+"([^"]+)"', re.I),
    re.compile(r"\bon\s+sheet\s+'([^']+)'", re.I),
    re.compile(r'\bin\s+sheet\s+"([^"]+)"', re.I),
    re.compile(r"\bin\s+sheet\s+'([^']+)'", re.I),
    re.compile(r"\bsheet\s*:\s*([^\s,?\.]+)", re.I),
    re.compile(r"\bon\s+sheet\s+([^\s,?\.]+)", re.I),
    re.compile(r"\bin\s+sheet\s+([^\s,?\.]+)", re.I),
]


def _catalog_match(query: str, sheet_names: list[str]) -> Optional[SheetMatch]:
    matches: list[str] = []
    for name in sheet_names:
        if re.search(rf"\b{re.escape(name)}\b", query, re.I):
            matches.append(name)
    if not matches:
        return None
    best = max(matches, key=len)
    return SheetMatch(sheet_name=best, confidence=0.95, source="catalog_substring")


def _pattern_match(query: str, sheet_names: list[str]) -> Optional[SheetMatch]:
    catalog = {name.lower(): name for name in sheet_names}
    for pattern in _SHEET_PATTERNS:
        m = pattern.search(query)
        if not m:
            continue
        raw = m.group(1).strip()
        if raw.lower() in catalog:
            return SheetMatch(sheet_name=catalog[raw.lower()], confidence=1.0, source="pattern")
    return None


def resolve_sheet_name(
    query: str,
    sheet_names: list[str],
    *,
    cli_sheet: str | None = None,
) -> Optional[SheetMatch]:
    if cli_sheet:
        catalog = {name.lower(): name for name in sheet_names}
        key = cli_sheet.strip().lower()
        if key in catalog:
            return SheetMatch(sheet_name=catalog[key], confidence=1.0, source="cli")
        return SheetMatch(sheet_name=cli_sheet.strip(), confidence=0.5, source="cli_unverified")

    pattern = _pattern_match(query, sheet_names)
    if pattern:
        return pattern

    return _catalog_match(query, sheet_names)


def validate_llm_sheet(sheet_name: str | None, sheet_names: list[str]) -> Optional[str]:
    if not sheet_name:
        return None
    catalog = {name.lower(): name for name in sheet_names}
    return catalog.get(sheet_name.strip().lower())
