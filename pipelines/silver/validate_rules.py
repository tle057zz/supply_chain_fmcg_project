"""Day 3.3 — Silver validation rules (v0).

Invalid rows are quarantined with auditable reason codes.
Aligned with SupplyChainIQ_Project_Plan.md §5.4 and KPI catalog guardrails.
"""

from __future__ import annotations

from typing import Any

# Typed order tuple indexes (must match build_silver.type_order_row)
O_BATCH = 0
O_ITEM = 1
O_ORDER = 2
O_DATE = 3
O_QTY = 4
O_TOTAL = 5
O_PROFIT = 6

# Typed outcome tuple indexes
X_BATCH = 0
X_ITEM = 1
X_ORDER = 2
X_ORDER_DATE = 3
X_SHIP_DATE = 4
X_LATE = 9


def validate_order_row(typed: tuple[Any, ...], raw: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if typed[O_ITEM] is None:
        reasons.append("missing_order_item_id")
    if typed[O_ORDER] is None:
        reasons.append("missing_order_id")
    if typed[O_DATE] is None:
        reasons.append("missing_or_invalid_order_date")
    if typed[O_QTY] is None:
        reasons.append("missing_or_invalid_quantity")
    elif typed[O_QTY] < 0:
        reasons.append("negative_quantity")
    if typed[O_TOTAL] is None:
        reasons.append("missing_or_invalid_order_item_total")
    return reasons


def validate_outcome_row(typed: tuple[Any, ...], raw: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if typed[X_ITEM] is None:
        reasons.append("missing_order_item_id")
    if typed[X_ORDER] is None:
        reasons.append("missing_order_id")
    if typed[X_SHIP_DATE] is None:
        reasons.append("missing_or_invalid_shipping_date")
    if typed[X_LATE] is None:
        reasons.append("missing_or_invalid_late_delivery_risk")
    return reasons


def apply_duplicate_item_rules(
    typed_rows: list[tuple[Any, ...]],
    reason_lists: list[list[str]],
    *,
    item_index: int,
) -> None:
    """First occurrence of an order_item_id wins; later ones get duplicate reason."""
    seen: set[int] = set()
    for i, typed in enumerate(typed_rows):
        item_id = typed[item_index]
        if item_id is None:
            continue
        if item_id in seen:
            if "duplicate_order_item_id_in_batch" not in reason_lists[i]:
                reason_lists[i].append("duplicate_order_item_id_in_batch")
        else:
            seen.add(item_id)


def inject_demo_violations(
    rows: list[dict[str, Any]],
    event_type: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Mutate in-memory copies to exercise quarantine (does not change Bronze)."""
    if event_type != "order":
        raise SystemExit("--inject-violations is supported for order batches only")
    if len(rows) < 8:
        raise SystemExit("Need at least 8 rows to inject demo violations")

    out = [dict(r) for r in rows]
    planned = [
        "missing_order_id",
        "missing_order_item_id",
        "negative_quantity",
        "missing_or_invalid_order_date",
        "duplicate_order_item_id_in_batch",
    ]
    out[0]["order_id"] = ""
    out[1]["order_item_id"] = ""
    out[2]["order_item_quantity"] = "-5"
    out[3]["order_date"] = "not-a-date"
    # Force duplicate of a later row's item id (first occurrence of that id stays valid).
    out[4]["order_item_id"] = out[5]["order_item_id"]
    return out, planned
