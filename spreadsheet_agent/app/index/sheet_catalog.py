"""Per-sheet index built from compiled artifacts."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def build_sheet_catalog(store: Any) -> dict[str, Any]:
    """Build deterministic per-sheet signals from ArtifactStore."""
    chunks_by_sheet: dict[str, list[str]] = defaultdict(list)
    for chunk in store.chunks:
        text = (chunk.get("embedding_text") or "")[:240]
        if text:
            chunks_by_sheet[chunk["sheet_name"]].append(text)

    sheets: dict[str, dict[str, Any]] = {}
    for name in store.sheet_names:
        block_counts: dict[str, int] = defaultdict(int)
        domains: set[str] = set()
        sample_headers: list[str] = []
        has_values_grid = False
        matrix_block_id = ""

        for bid in store.blocks_by_sheet.get(name, []):
            block = store.blocks_by_id.get(bid) or {}
            btype = block.get("type", "unknown")
            block_counts[btype] += 1
            sem = block.get("semantic") or {}
            domain = sem.get("domain_guess")
            if domain:
                domains.add(str(domain))
            table = block.get("table") or {}
            if table and not sample_headers:
                sample_headers = [
                    str(c.get("name", ""))
                    for c in (table.get("columns") or [])[:12]
                    if c.get("name")
                ]
            if bid in store.values_by_block_id:
                has_values_grid = True

        ctx = store.sheet_scan_context(name)
        if ctx:
            has_values_grid = True
            matrix_block_id = ctx.get("matrix_block_id") or ""

        sheets[name] = {
            "sheet_name": name,
            "block_counts_by_type": dict(block_counts),
            "domains": sorted(domains),
            "sample_headers": sample_headers,
            "has_values_grid": has_values_grid,
            "matrix_block_id": matrix_block_id,
            "retrieval_snippets": chunks_by_sheet.get(name, [])[:2],
        }

    return {
        "sheets": sheets,
        "sheet_names": list(store.sheet_names),
    }


def catalog_cache_path(artifacts_dir: Path) -> Path:
    return Path(artifacts_dir) / ".sheet_catalog.json"


def load_or_build_catalog(store: Any, force: bool = False) -> dict[str, Any]:
    path = catalog_cache_path(store.artifacts_dir)
    current_hash = store.source_mtime_hash()

    if not force and path.exists():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if cached.get("source_hash") == current_hash and cached.get("sheets"):
                logger.info("Loaded sheet catalog (%d sheets)", len(cached["sheets"]))
                return cached
        except Exception as e:
            logger.debug("Sheet catalog cache read failed: %s", e)

    catalog = build_sheet_catalog(store)
    catalog["source_hash"] = current_hash
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    logger.info("Built sheet catalog (%d sheets)", len(catalog["sheets"]))
    return catalog
