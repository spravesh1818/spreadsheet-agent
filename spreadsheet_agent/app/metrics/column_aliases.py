"""Column alias groups for semantic header matching."""

from __future__ import annotations

import re

MEASURE_GROUPS: dict[str, list[str]] = {
    "starting_inventory": [
        "starting inv.",
        "starting inv",
        "starting inventory",
        "beginning inventory",
    ],
    "inv_turn": [
        "inv. turn",
        "inv turn",
        "inventory turn",
    ],
    "on_hand_units": [
        "current on hand in units",
        "on hand in units",
        "units on hand",
        "current on hand",
        "on hand units",
        "current inv.",
        "current inv",
        "current inventory",
        "inv. units",
    ],
    "on_hand_cases": [
        "on hand decimal cases",
        "available decimal cases",
        "committed decimal cases",
    ],
}

ITEM_COLUMN_ALIASES: list[str] = [
    "item names",
    "item name",
    "item",
    "product description",
    "product id",
    "sku",
]

DEFAULT_MEASURE_GROUP = "on_hand_units"

_DATE_SUFFIX_RE = re.compile(
    r"\s+\d{1,2}/\d{1,2}(?:/\d{2,4})?\s*$",
    re.I,
)


def normalize_measure_header(text: str) -> str:
    norm = " ".join(str(text).lower().strip().split())
    norm = _DATE_SUFFIX_RE.sub("", norm).strip()
    norm = norm.rstrip(".")
    return norm


def measure_group_for_query(query: str) -> str:
    from spreadsheet_agent.app.metrics.measure_resolver import measure_group_for_query as resolve

    return resolve(query)


def measure_group_label(group: str) -> str:
    labels = {
        "starting_inventory": "Starting inventory",
        "inv_turn": "Inventory turn",
        "on_hand_units": "Current on hand units",
        "on_hand_cases": "On hand decimal cases",
    }
    return labels.get(group, group.replace("_", " "))
