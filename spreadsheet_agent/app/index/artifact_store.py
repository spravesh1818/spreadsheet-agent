import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ArtifactStore:
    """Loads artifact.json, artifact_ui.json, and artifact_retrieval.jsonl."""

    def __init__(self, artifacts_dir: Path):
        self.artifacts_dir = Path(artifacts_dir)
        self.artifact_path = self.artifacts_dir / "artifact.json"
        self.ui_path = self.artifacts_dir / "artifact_ui.json"
        self.retrieval_path = self.artifacts_dir / "artifact_retrieval.jsonl"
        self.values_path = self.artifacts_dir / "artifact_values.jsonl"

        self.workbook_meta: dict[str, Any] = {}
        self.chunks: list[dict[str, Any]] = []
        self.blocks_by_id: dict[str, dict[str, Any]] = {}
        self.blocks_by_sheet: dict[str, list[str]] = {}
        self.ui_by_block_id: dict[str, dict[str, Any]] = {}
        self.values_by_block_id: dict[str, list[dict[str, Any]]] = {}
        self._grids_by_block: dict[str, dict[tuple[int, int], Any]] = {}
        self.sheet_names: list[str] = []

        self._load()

    def _load(self) -> None:
        if not self.artifact_path.exists():
            raise FileNotFoundError(f"Missing {self.artifact_path}")

        artifact = json.loads(self.artifact_path.read_text(encoding="utf-8"))
        self.workbook_meta = artifact.get("workbook", {})

        for sheet in artifact.get("sheets", []):
            name = sheet["sheet_name"]
            self.sheet_names.append(name)
            ids: list[str] = []
            for block in sheet.get("blocks", []):
                bid = block["block_id"]
                self.blocks_by_id[bid] = {**block, "sheet_name": name}
                ids.append(bid)
            self.blocks_by_sheet[name] = ids

        if self.retrieval_path.exists():
            for line in self.retrieval_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    self.chunks.append(json.loads(line))
        else:
            logger.warning("No retrieval jsonl at %s", self.retrieval_path)

        if self.ui_path.exists():
            ui = json.loads(self.ui_path.read_text(encoding="utf-8"))
            for sheet in ui.get("sheets", []):
                for block in sheet.get("blocks", []):
                    self.ui_by_block_id[block["block_id"]] = block
        else:
            logger.warning("No UI artifact at %s", self.ui_path)

        if self.values_path.exists():
            for line in self.values_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                bid = rec.get("block_id")
                if bid:
                    self.values_by_block_id.setdefault(bid, []).append(rec)
        else:
            logger.warning("No values jsonl at %s", self.values_path)

        self._grids_by_block: dict[str, dict[tuple[int, int], Any]] = {}
        self._sheet_grids: dict[str, dict[tuple[int, int], Any]] = {}
        self._matrix_blocks_by_sheet: dict[str, dict[str, str]] = {}
        for bid, recs in self.values_by_block_id.items():
            grid: dict[tuple[int, int], Any] = {}
            for rec in recs:
                grid[(rec["r"], rec["c"])] = rec.get("computed_v")
            self._grids_by_block[bid] = grid

        for sheet_name in self.sheet_names:
            merged: dict[tuple[int, int], Any] = {}
            matrix_block_id = ""
            matrix_range = ""
            for bid in self.blocks_by_sheet.get(sheet_name, []):
                block = self.blocks_by_id.get(bid) or {}
                block_grid = self._grids_by_block.get(bid)
                if not block_grid:
                    continue
                merged.update(block_grid)
                if block.get("type") == "timeline":
                    matrix_block_id = bid
                    matrix_range = (block.get("geometry") or {}).get("range", "")
            if merged:
                self._sheet_grids[sheet_name] = merged
                if matrix_block_id:
                    self._matrix_blocks_by_sheet[sheet_name] = {
                        "block_id": matrix_block_id,
                        "range": matrix_range,
                    }

        missing = [
            c["block_id"]
            for c in self.chunks
            if c.get("block_id") and c["block_id"] not in self.blocks_by_id
        ]
        if missing:
            logger.warning("%d chunk(s) reference missing block_ids", len(missing))

    def get_block(self, block_id: str) -> dict[str, Any] | None:
        return self.blocks_by_id.get(block_id)

    def get_ui_block(self, block_id: str) -> dict[str, Any] | None:
        return self.ui_by_block_id.get(block_id)

    def get_values_for_block(self, block_id: str) -> list[dict[str, Any]]:
        return self.values_by_block_id.get(block_id, [])

    def grid_for_block(self, block_id: str) -> dict[tuple[int, int], Any]:
        return self._grids_by_block.get(block_id, {})

    def iter_table_blocks(
        self, sheet_name: str | None = None
    ):
        sheets = [sheet_name] if sheet_name else self.sheet_names
        for name in sheets:
            for bid in self.blocks_by_sheet.get(name, []):
                block = self.blocks_by_id.get(bid)
                if not block or block.get("type") != "table":
                    continue
                if bid not in self.values_by_block_id:
                    continue
                yield block

    def iter_scannable_blocks(self, sheet_name: str | None = None):
        sheets = [sheet_name] if sheet_name else self.sheet_names
        for name in sheets:
            for bid in self.blocks_by_sheet.get(name, []):
                block = self.blocks_by_id.get(bid)
                if not block:
                    continue
                if block.get("type") not in ("table", "timeline"):
                    continue
                if bid not in self.values_by_block_id:
                    continue
                yield block

    def grid_for_sheet(self, sheet_name: str) -> dict[tuple[int, int], Any]:
        return self._sheet_grids.get(sheet_name, {})

    def sheet_scan_context(self, sheet_name: str) -> dict[str, Any] | None:
        grid = self._sheet_grids.get(sheet_name)
        if not grid:
            return None
        matrix = self._matrix_blocks_by_sheet.get(sheet_name, {})
        block_id = matrix.get("block_id") or ""
        block_range = matrix.get("range") or ""
        if not block_id:
            for bid in self.blocks_by_sheet.get(sheet_name, []):
                if bid in self.values_by_block_id:
                    block = self.blocks_by_id.get(bid) or {}
                    block_id = bid
                    block_range = (block.get("geometry") or {}).get("range", "")
                    break
        return {
            "grid": grid,
            "matrix_block_id": block_id,
            "matrix_range": block_range,
        }

    def block_id_for_cell(self, sheet_name: str, row: int, col: int) -> tuple[str, str]:
        for bid in self.blocks_by_sheet.get(sheet_name, []):
            grid = self._grids_by_block.get(bid)
            if not grid or (row, col) not in grid:
                continue
            block = self.blocks_by_id.get(bid) or {}
            return bid, (block.get("geometry") or {}).get("range", "")
        return "", ""

    def source_mtime_hash(self) -> str:
        import hashlib

        parts = []
        for p in (self.artifact_path, self.retrieval_path, self.values_path):
            if p.exists():
                parts.append(f"{p}:{p.stat().st_mtime_ns}")
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
