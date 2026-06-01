from typing import Any


def compact_block(block: dict[str, Any]) -> dict[str, Any]:
    """Shrink a full artifact block for LLM context."""
    out: dict[str, Any] = {
        "block_id": block.get("block_id"),
        "type": block.get("type"),
        "sheet_name": block.get("sheet_name"),
        "geometry": block.get("geometry"),
        "confidence": block.get("confidence"),
        "semantic": block.get("semantic"),
    }
    if block.get("table"):
        t = block["table"]
        out["table"] = {
            "section_title": t.get("section_title"),
            "header_rows_relative": t.get("header_rows_relative"),
            "columns": t.get("columns"),
            "row_count": t.get("row_count"),
            "col_count": t.get("col_count"),
            "density": t.get("density"),
            "sample_rows": t.get("sample_rows"),
            "resolved_sample_rows": t.get("resolved_sample_rows"),
        }
    if block.get("timeline"):
        out["timeline"] = block["timeline"]
    if block.get("formula_patterns"):
        out["formula_patterns"] = block["formula_patterns"][:5]
    return out
