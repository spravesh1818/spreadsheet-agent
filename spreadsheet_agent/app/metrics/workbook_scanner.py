"""Deterministic cross-sheet item metric scan over artifact values."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from rapidfuzz import fuzz

from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.metrics.column_aliases import (
    MEASURE_GROUPS,
    measure_group_label,
)
from spreadsheet_agent.app.metrics.header_matcher import (
    MATCH_THRESHOLD,
    detect_on_hand_column,
    list_measure_headers_on_sheet,
    resolve_measure_column_from_headers,
    score_item_header,
    score_measure_header,
)
from spreadsheet_agent.app.metrics.measure_resolver import resolve_measure_from_query

ITEM_MATCH_THRESHOLD = 88


@dataclass
class MetricHit:
    sheet_name: str
    block_id: str
    range: str
    item: str
    matched_item: str
    measure_header: str
    value: Any
    item_row: int
    measure_col: int


@dataclass
class ScanResult:
    item_query: str
    measure_group: str
    rows: list[MetricHit] = field(default_factory=list)
    total: float = 0.0
    skipped: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None
    suggestion: str | None = None
    available_columns: list[str] = field(default_factory=list)
    ambiguous: bool = False


def _is_numeric(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _grid_rows(grid: dict[tuple[int, int], Any]) -> list[int]:
    return sorted({r for r, _ in grid})


def _row_cells(grid: dict[tuple[int, int], Any], row: int) -> dict[int, Any]:
    return {c: v for (r, c), v in grid.items() if r == row}


def _string_headers_in_grid(
    grid: dict[tuple[int, int], Any],
) -> list[tuple[int, int, str]]:
    headers: list[tuple[int, int, str]] = []
    for row in _grid_rows(grid):
        for col, val in _row_cells(grid, row).items():
            if isinstance(val, str) and val.strip():
                headers.append((row, col, val.strip()))
    return headers


def _detect_columns_from_grid(
    grid: dict[tuple[int, int], Any],
    query: str,
    measure_group: str,
) -> tuple[Optional[int], Optional[int], Optional[int], Optional[str]]:
    """Return header_row, item_col, measure_col, measure_header_text."""
    best: tuple[int, int, int, str, int, int] | None = None

    for row in _grid_rows(grid):
        cells = _row_cells(grid, row)
        item_col: int | None = None
        measure_col: int | None = None
        measure_text = ""
        item_score = 0
        measure_score = 0

        for col, val in cells.items():
            if not isinstance(val, str):
                continue
            iscore = score_item_header(val)
            mscore = score_measure_header(
                val, query, measure_group=measure_group
            )
            if iscore >= MATCH_THRESHOLD and iscore >= item_score:
                item_score = iscore
                item_col = col
            if mscore >= MATCH_THRESHOLD and mscore >= measure_score:
                measure_score = mscore
                measure_col = col
                measure_text = val

        if item_col is not None and measure_col is not None:
            combined = item_score + measure_score
            if best is None or combined > best[4] + best[5]:
                best = (row, item_col, measure_col, measure_text, item_score, measure_score)

    if best is None:
        return None, None, None, None
    header_row, item_col, measure_col, measure_text, _, _ = best
    return header_row, item_col, measure_col, measure_text


def _find_item_row(
    grid: dict[tuple[int, int], Any],
    item_col: int,
    header_row: int,
    item_query: str,
    *,
    allow_total: bool,
    measure_col: int | None = None,
) -> tuple[Optional[int], Optional[str]]:
    qnorm = item_query.strip().lower()
    candidates: list[tuple[int, str, int]] = []

    for row in _grid_rows(grid):
        if row <= header_row:
            continue
        val = grid.get((row, item_col))
        if val is None or not isinstance(val, str):
            continue
        label = val.strip()
        if not label:
            continue
        if label.lower() == "total" and not allow_total:
            continue
        score = fuzz.token_set_ratio(qnorm, label.lower())
        if score >= ITEM_MATCH_THRESHOLD:
            candidates.append((row, label, score))

    if not candidates:
        return None, None

    if measure_col is not None and len(candidates) > 1:
        numeric = [
            (row, label, score)
            for row, label, score in candidates
            if _is_numeric(grid.get((row, measure_col)))
        ]
        if numeric:
            numeric.sort(key=lambda t: (-t[2], t[0]))
            row, label, _ = numeric[0]
            return row, label

    candidates.sort(key=lambda t: (-t[2], t[0]))
    row, label, _ = candidates[0]
    return row, label


def _scan_matrix_on_sheet(
    store: ArtifactStore,
    sheet_name: str,
    item_query: str,
    measure_group: str,
    query: str,
    allow_total: bool,
) -> tuple[list[MetricHit], list[dict[str, str]]]:
    sheet_data = store.sheet_scan_context(sheet_name)
    if not sheet_data:
        return [], [{"sheet": sheet_name, "reason": "no_values"}]

    grid = sheet_data["grid"]
    block_id = sheet_data["matrix_block_id"]
    block_range = sheet_data["matrix_range"]
    hits: list[MetricHit] = []
    skipped: list[dict[str, str]] = []

    header_candidates = _string_headers_in_grid(grid)
    measure_match = resolve_measure_column_from_headers(
        query,
        [(col, text) for _, col, text in header_candidates],
        measure_group=measure_group,
    )
    if measure_match is None:
        skipped.append(
            {"sheet": sheet_name, "block_id": block_id, "reason": "no_matching_headers"}
        )
        return hits, skipped

    measure_col, measure_header, _ = measure_match
    header_row = min(
        (row for row, col, _ in header_candidates if col == measure_col),
        default=1,
    )
    item_col = 1
    for _, col, text in header_candidates:
        if score_item_header(text) >= MATCH_THRESHOLD:
            item_col = col
            header_row = min(header_row, next(r for r, c, _ in header_candidates if c == col))
            break

    item_row, matched_item = _find_item_row(
        grid,
        item_col,
        header_row,
        item_query,
        allow_total=allow_total,
        measure_col=measure_col,
    )
    if item_row is None:
        skipped.append(
            {"sheet": sheet_name, "block_id": block_id, "reason": "item_not_found"}
        )
        return hits, skipped

    value = grid.get((item_row, measure_col))
    if not _is_numeric(value):
        skipped.append(
            {"sheet": sheet_name, "block_id": block_id, "reason": "non_numeric_value"}
        )
        return hits, skipped

    hit_block_id, hit_range = store.block_id_for_cell(
        sheet_name, item_row, measure_col
    )
    if hit_block_id:
        block_id = hit_block_id
        block_range = hit_range

    hits.append(
        MetricHit(
            sheet_name=sheet_name,
            block_id=block_id,
            range=block_range,
            item=item_query,
            matched_item=matched_item or item_query,
            measure_header=measure_header,
            value=value,
            item_row=item_row,
            measure_col=measure_col,
        )
    )
    return hits, skipped


def _collect_sheet_headers(store: ArtifactStore, sheet_name: str) -> list[str]:
    ctx = store.sheet_scan_context(sheet_name)
    if not ctx:
        return []
    headers = _string_headers_in_grid(ctx["grid"])
    return list_measure_headers_on_sheet([(col, text) for _, col, text in headers])


def _build_missing_measure_failure(
    store: ArtifactStore,
    sheet_name: str,
    measure_group: str,
) -> tuple[str, str | None, list[str]]:
    available = _collect_sheet_headers(store, sheet_name)
    label = measure_group_label(measure_group)
    on_hand_header: str | None = None
    ctx = store.sheet_scan_context(sheet_name)
    if ctx:
        raw_headers = _string_headers_in_grid(ctx["grid"])
        on_hand_header = detect_on_hand_column([(col, text) for _, col, text in raw_headers])

    error = (
        f"{label} is not available on sheet `{sheet_name}`. "
        f"Available columns: {', '.join(f'`{h}`' for h in available) or 'none detected'}."
    )
    suggestion = None
    if measure_group != "on_hand_units" and on_hand_header:
        suggestion = 'Did you mean "Current on hand units"?'
    return error, suggestion, available


def scan_item_metric(
    store: ArtifactStore,
    item_query: str,
    measure_hint: str,
    *,
    sheet_filter: str | None = None,
    query: str | None = None,
) -> ScanResult:
    full_query = query or measure_hint or item_query
    resolution = resolve_measure_from_query(full_query)
    if resolution.ambiguous:
        return ScanResult(
            item_query=item_query,
            measure_group="ambiguous",
            ambiguous=True,
            error=(
                "Your question mentions inventory but not a specific metric. "
                "Try 'starting inventory', 'units on hand', or 'inv turn'."
            ),
        )

    measure_group = resolution.measure_group or "on_hand_units"
    allow_total = "total" in item_query.lower() or item_query.lower().strip() == "total"
    result = ScanResult(item_query=item_query, measure_group=measure_group)

    sheets = [sheet_filter] if sheet_filter else store.sheet_names

    for sheet_name in sheets:
        table_hit_found = False
        for block in store.iter_table_blocks(sheet_name):
            bid = block["block_id"]
            grid = store.grid_for_block(bid)
            if not grid:
                result.skipped.append(
                    {"sheet": sheet_name, "block_id": bid, "reason": "no_values"}
                )
                continue

            header_row, item_col, measure_col, measure_header = _detect_columns_from_grid(
                grid, full_query, measure_group
            )
            if header_row is None or item_col is None or measure_col is None:
                result.skipped.append(
                    {"sheet": sheet_name, "block_id": bid, "reason": "no_matching_headers"}
                )
                continue

            item_row, matched_item = _find_item_row(
                grid,
                item_col,
                header_row,
                item_query,
                allow_total=allow_total,
                measure_col=measure_col,
            )
            if item_row is None:
                result.skipped.append(
                    {"sheet": sheet_name, "block_id": bid, "reason": "item_not_found"}
                )
                continue

            value = grid.get((item_row, measure_col))
            if not _is_numeric(value):
                result.skipped.append(
                    {"sheet": sheet_name, "block_id": bid, "reason": "non_numeric_value"}
                )
                continue

            geom = block.get("geometry") or {}
            result.rows.append(
                MetricHit(
                    sheet_name=sheet_name,
                    block_id=bid,
                    range=geom.get("range", ""),
                    item=item_query,
                    matched_item=matched_item or item_query,
                    measure_header=measure_header or "",
                    value=value,
                    item_row=item_row,
                    measure_col=measure_col,
                )
            )
            table_hit_found = True

        if not table_hit_found or measure_group in ("starting_inventory", "inv_turn"):
            matrix_hits, matrix_skipped = _scan_matrix_on_sheet(
                store,
                sheet_name,
                item_query,
                measure_group,
                full_query,
                allow_total,
            )
            result.rows.extend(matrix_hits)
            result.skipped.extend(matrix_skipped)

    if measure_group in MEASURE_GROUPS and result.rows:
        seen: set[tuple[str, int, int]] = set()
        deduped: list[MetricHit] = []
        for hit in result.rows:
            key = (hit.sheet_name, hit.item_row, hit.measure_col)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(hit)
        result.rows = deduped

    result.total = sum(float(h.value) for h in result.rows)
    result.rows.sort(key=lambda h: h.sheet_name)

    if not result.rows and sheet_filter:
        error, suggestion, available = _build_missing_measure_failure(
            store, sheet_filter, measure_group
        )
        result.error = error
        result.suggestion = suggestion
        result.available_columns = available

    return result


def scan_result_to_dict(result: ScanResult) -> dict[str, Any]:
    out: dict[str, Any] = {
        "item_query": result.item_query,
        "measure_group": result.measure_group,
        "total": result.total,
        "rows": [
            {
                "sheet_name": h.sheet_name,
                "block_id": h.block_id,
                "range": h.range,
                "item": h.item,
                "matched_item": h.matched_item,
                "measure_header": h.measure_header,
                "value": h.value,
            }
            for h in result.rows
        ],
        "skipped_count": len(result.skipped),
    }
    if result.error:
        out["error"] = result.error
    if result.suggestion:
        out["suggestion"] = result.suggestion
    if result.available_columns:
        out["available_columns"] = result.available_columns
    if result.ambiguous:
        out["ambiguous"] = True
    return out
