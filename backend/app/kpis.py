"""Read published Gold KPIs. Does not recompute from fact tables."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn

SNAPSHOT_SQL = """
    SELECT
        run_id,
        snapshot_at,
        silver_fingerprint,
        orders,
        units,
        revenue,
        profit,
        outcome_count,
        late_count,
        late_shipping_rate
    FROM gold.current_snapshot
"""

SLICE_SQL = """
    SELECT
        market,
        shipping_mode,
        orders,
        units,
        revenue,
        profit,
        outcome_count,
        late_count,
        late_shipping_rate
    FROM gold.kpi_by_market_mode
    WHERE snapshot_at = %s
      AND (%s::text IS NULL OR market = %s)
      AND (%s::text IS NULL OR shipping_mode = %s)
    ORDER BY market, shipping_mode
"""

_RATE_SCALE = Decimal("0.00000001")


def _money(value: Any) -> Decimal:
    return Decimal(value)


def _count(value: Any) -> int:
    return int(value)


def _rate(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)


def sum_slices(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Add published slice columns. Rate is late_count / outcome_count."""
    outcome_count = sum(_count(row["outcome_count"]) for row in rows)
    late_count = sum(_count(row["late_count"]) for row in rows)
    rate = None
    if outcome_count:
        rate = (Decimal(late_count) / Decimal(outcome_count)).quantize(_RATE_SCALE)
    return {
        "orders": sum(_count(row["orders"]) for row in rows),
        "units": sum(_count(row["units"]) for row in rows),
        "revenue": sum((_money(row["revenue"]) for row in rows), Decimal(0)),
        "profit": sum((_money(row["profit"]) for row in rows), Decimal(0)),
        "outcome_count": outcome_count,
        "late_count": late_count,
        "late_shipping_rate": rate,
    }


def _totals_from_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "orders": _count(row["orders"]),
        "units": _count(row["units"]),
        "revenue": _money(row["revenue"]),
        "profit": _money(row["profit"]),
        "outcome_count": _count(row["outcome_count"]),
        "late_count": _count(row["late_count"]),
        "late_shipping_rate": _rate(row["late_shipping_rate"]),
    }


def _slice_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "market": row["market"],
        "shipping_mode": row["shipping_mode"],
        **_totals_from_snapshot(row),
    }


def assemble_kpis(
    snapshot: dict[str, Any],
    slices: list[dict[str, Any]],
    *,
    market: str | None,
    shipping_mode: str | None,
) -> dict[str, Any]:
    filtered = market is not None or shipping_mode is not None
    totals = sum_slices(slices) if filtered else _totals_from_snapshot(snapshot)
    return {
        "snapshot_at": snapshot["snapshot_at"],
        "run_id": _count(snapshot["run_id"]),
        "silver_fingerprint": snapshot["silver_fingerprint"],
        "market": market,
        "shipping_mode": shipping_mode,
        "totals": totals,
        "slices": [_slice_payload(row) for row in slices],
    }


def fetch_kpis(
    market: str | None = None,
    shipping_mode: str | None = None,
) -> dict[str, Any] | None:
    """Return the current Gold KPI payload, or None when Gold is unpublished."""
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(SNAPSHOT_SQL)
                snapshot = cur.fetchone()
            except psycopg2.OperationalError as exc:
                raise WarehouseUnavailable(str(exc)) from exc
            except psycopg2.Error:
                return None
            if snapshot is None:
                return None
            cur.execute(
                SLICE_SQL,
                (
                    snapshot["snapshot_at"],
                    market,
                    market,
                    shipping_mode,
                    shipping_mode,
                ),
            )
            slices = list(cur.fetchall())
    finally:
        conn.close()
    return assemble_kpis(
        dict(snapshot),
        [dict(row) for row in slices],
        market=market,
        shipping_mode=shipping_mode,
    )
