"""Lightweight sheet probe for metric discovery (matrix grids first)."""

from __future__ import annotations

from typing import Any

from spreadsheet_agent.app.metrics.measure_resolver import resolve_measure_from_query
from spreadsheet_agent.app.metrics.workbook_scanner import _scan_matrix_on_sheet


def probe_metric_sheets(
    store: Any,
    item_query: str,
    query: str,
    *,
    sheet_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Return ranked sheet candidates where item+measure appear resolvable.
    Uses matrix sheet context only to keep probes cheap.
    """
    full_query = query or item_query
    resolution = resolve_measure_from_query(full_query)
    measure_group = resolution.measure_group or "on_hand_units"
    allow_total = "total" in item_query.lower()

    candidates: list[dict[str, Any]] = []
    names = sheet_names if sheet_names is not None else store.sheet_names

    for sheet_name in names:
        if not store.sheet_scan_context(sheet_name):
            continue
        hits, _ = _scan_matrix_on_sheet(
            store,
            sheet_name,
            item_query,
            measure_group,
            full_query,
            allow_total,
        )
        if not hits:
            continue
        hit = hits[0]
        candidates.append(
            {
                "sheet_name": sheet_name,
                "score": 0.9,
                "reason": "metric_probe",
                "signals": {
                    "value": hit.value,
                    "measure_header": hit.measure_header,
                    "block_id": hit.block_id,
                },
            }
        )

    candidates.sort(key=lambda c: c["sheet_name"])
    return candidates
