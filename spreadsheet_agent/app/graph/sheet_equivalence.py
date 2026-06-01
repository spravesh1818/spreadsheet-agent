"""Group multi-sheet metric hits by value equivalence."""

from __future__ import annotations

from typing import Any

from rapidfuzz import fuzz


def _round_value(val: Any) -> str:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return f"{float(val):.6g}"
    return str(val)


def group_metric_rows(
    rows: list[dict[str, Any]],
    measure_group: str = "",
) -> list[dict[str, Any]]:
    """Cluster rows by item+value; label identical vs conflicting layouts."""
    if not rows:
        return []

    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        item_key = (row.get("matched_item") or row.get("item") or "").strip().lower()
        value_key = _round_value(row.get("value"))
        key = (item_key, value_key)
        buckets.setdefault(key, []).append(row)

    groups: list[dict[str, Any]] = []
    for (item_key, value_key), members in buckets.items():
        if len(members) == 1:
            groups.append(
                {
                    "group_type": "unique",
                    "item": members[0].get("item"),
                    "value": members[0].get("value"),
                    "measure_group": measure_group,
                    "sheet_names": [members[0]["sheet_name"]],
                    "rows": members,
                    "summary": f"Unique value {value_key} on {members[0]['sheet_name']}",
                }
            )
            continue

        headers = [m.get("measure_header") or "" for m in members]
        header_scores = [
            fuzz.token_set_ratio(headers[0], h) if headers[0] and h else 0
            for h in headers[1:]
        ]
        same_header = all(s >= 90 for s in header_scores) if header_scores else True

        if same_header:
            group_type = "identical_mirror"
            summary = (
                f"Same value {value_key} on {len(members)} sheets "
                "(likely copies; identical measure headers)"
            )
        else:
            group_type = "same_value_diff_layout"
            summary = (
                f"Same value {value_key} on {len(members)} sheets "
                "with different layout/header wording"
            )

        groups.append(
            {
                "group_type": group_type,
                "item": members[0].get("item"),
                "value": members[0].get("value"),
                "measure_group": measure_group,
                "sheet_names": [m["sheet_name"] for m in members],
                "rows": members,
                "summary": summary,
            }
        )

    conflicting = _find_conflicting_values(rows, measure_group)
    groups.extend(conflicting)
    return groups


def _find_conflicting_values(
    rows: list[dict[str, Any]],
    measure_group: str,
) -> list[dict[str, Any]]:
    """Same item label family but different numeric values."""
    by_item: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        item_key = (row.get("matched_item") or row.get("item") or "").strip().lower()
        by_item.setdefault(item_key, []).append(row)

    groups: list[dict[str, Any]] = []
    for item_key, members in by_item.items():
        values = {_round_value(m.get("value")) for m in members}
        if len(values) <= 1:
            continue
        groups.append(
            {
                "group_type": "conflicting",
                "item": members[0].get("item"),
                "value": None,
                "measure_group": measure_group,
                "sheet_names": [m["sheet_name"] for m in members],
                "rows": members,
                "summary": (
                    f"Different values for item '{members[0].get('item')}': "
                    + ", ".join(
                        f"{m['sheet_name']}={m.get('value')}"
                        for m in sorted(members, key=lambda x: x["sheet_name"])
                    )
                ),
            }
        )
    return groups


def format_equivalence_summary(groups: list[dict[str, Any]]) -> str:
    if not groups:
        return ""
    lines = ["**Cross-sheet summary**"]
    for g in groups:
        if g["group_type"] in ("identical_mirror", "same_value_diff_layout", "conflicting"):
            lines.append(f"- {g['summary']}")
    return "\n".join(lines) if len(lines) > 1 else ""
