"""Deterministic structure operations on compiled artifacts."""

from __future__ import annotations

from typing import Any

from spreadsheet_agent.app.index.artifact_store import ArtifactStore


def count_blocks(
    store: ArtifactStore,
    sheet_name: str,
    block_type: str | None = None,
) -> dict[str, Any]:
    """Count blocks on a sheet, optionally filtered by block type."""
    bids = store.blocks_by_sheet.get(sheet_name, [])
    matched: list[dict[str, Any]] = []
    by_type: dict[str, int] = {}

    for bid in bids:
        block = store.blocks_by_id.get(bid)
        if not block:
            continue
        btype = block.get("type", "unknown")
        by_type[btype] = by_type.get(btype, 0) + 1
        if block_type and btype != block_type:
            continue
        geom = block.get("geometry") or {}
        matched.append(
            {
                "block_id": bid,
                "type": btype,
                "range": geom.get("range"),
                "sheet_name": sheet_name,
            }
        )

    return {
        "sheet_name": sheet_name,
        "block_type_filter": block_type,
        "count": len(matched),
        "counts_by_type": by_type,
        "blocks": matched[:50],
    }
