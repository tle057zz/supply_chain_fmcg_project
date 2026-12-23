"""Read published chart grains. Pandas filters and rolls them up.

The API does not recompute these figures from fact tables.
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn

RATE_SCALE = Decimal("0.00000001")
DAY_SCALE = Decimal("0.01")

SNAPSHOT_SQL = """
    SELECT snapshot_at, late_shipping_rate, orders, revenue, profit,
           outcome_count, late_count
    FROM gold.current_snapshot
"""


class GoldNotPublished(Exception):
    """gold.current_snapshot has no row."""


class ChartsNotPublished(Exception):
    """Chart grains are missing for the current snapshot."""


def _connect():
    dsn = load_dsn()
    try:
        return connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc


def _rate(late_count: int, outcome_count: int) -> Decimal | None:
    if outcome_count <= 0:
        return None
    return (Decimal(late_count) / Decimal(outcome_count)).quantize(
        RATE_SCALE, rounding=ROUND_HALF_UP
    )


def _avg_days(total: Decimal, count: int) -> Decimal | None:
    if count <= 0:
        return None
    return (total / Decimal(count)).quantize(DAY_SCALE, rounding=ROUND_HALF_UP)


def _money(value: Any) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def _int(value: Any) -> int:
    return int(value or 0)


def _month_end(month_start: date) -> date:
    last = monthrange(month_start.year, month_start.month)[1]
    return date(month_start.year, month_start.month, last)


def _filter_frame(
    frame: pd.DataFrame,
    *,
    market: str | None,
    shipping_mode: str | None,
) -> pd.DataFrame:
    if frame.empty:
        return frame
    view = frame
    if market is not None and "market" in view.columns:
        view = view[view["market"] == market]
    if shipping_mode is not None and "shipping_mode" in view.columns:
        view = view[view["shipping_mode"] == shipping_mode]
    return view


def _mode_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    grouped = (
        frame.groupby("shipping_mode", dropna=False)
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            outcome_count=("outcome_count", "sum"),
            late_count=("late_count", "sum"),
            duration_count=("duration_count", "sum"),
            scheduled_days_sum=("scheduled_days_sum", "sum"),
            real_days_sum=("real_days_sum", "sum"),
            slower_count=("slower_count", "sum"),
            equal_count=("equal_count", "sum"),
            faster_count=("faster_count", "sum"),
        )
        .reset_index()
        .sort_values("shipping_mode")
    )
    rows = []
    for row in grouped.itertuples(index=False):
        outcome_count = _int(row.outcome_count)
        late_count = _int(row.late_count)
        duration_count = _int(row.duration_count)
        rows.append(
            {
                "shipping_mode": row.shipping_mode,
                "orders": _int(row.orders),
                "units": _int(row.units),
                "revenue": _money(row.revenue),
                "profit": _money(row.profit),
                "outcome_count": outcome_count,
                "late_count": late_count,
                "late_shipping_rate": _rate(late_count, outcome_count),
                "avg_scheduled_days": _avg_days(_money(row.scheduled_days_sum), duration_count),
                "avg_real_days": _avg_days(_money(row.real_days_sum), duration_count),
                "duration_count": duration_count,
                "slower_count": _int(row.slower_count),
                "equal_count": _int(row.equal_count),
                "faster_count": _int(row.faster_count),
            }
        )
    return rows


def _market_mode_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    rows = []
    ordered = frame.sort_values(["market", "shipping_mode"])
    for row in ordered.itertuples(index=False):
        outcome_count = _int(row.outcome_count)
        late_count = _int(row.late_count)
        rows.append(
            {
                "market": row.market,
                "shipping_mode": row.shipping_mode,
                "orders": _int(row.orders),
                "units": _int(row.units),
                "revenue": _money(row.revenue),
                "profit": _money(row.profit),
                "outcome_count": outcome_count,
                "late_count": late_count,
                "late_shipping_rate": _rate(late_count, outcome_count),
            }
        )
    return rows


def _monthly_rows(orders: pd.DataFrame, late: pd.DataFrame) -> list[dict[str, Any]]:
    order_month = (
        orders.groupby("month_start", dropna=False)
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
        )
        .reset_index()
        if not orders.empty
        else pd.DataFrame(columns=["month_start", "orders", "units", "revenue", "profit"])
    )
    late_month = (
        late.groupby("month_start", dropna=False)
        .agg(outcome_count=("outcome_count", "sum"), late_count=("late_count", "sum"))
        .reset_index()
        if not late.empty
        else pd.DataFrame(columns=["month_start", "outcome_count", "late_count"])
    )
    merged = order_month.merge(late_month, on="month_start", how="outer").sort_values(
        "month_start"
    )
    rows = []
    for row in merged.itertuples(index=False):
        month_start = pd.Timestamp(row.month_start).date()
        outcome_count = _int(getattr(row, "outcome_count", 0))
        late_count = _int(getattr(row, "late_count", 0))
        rows.append(
            {
                "month_start": month_start,
                "month_end": _month_end(month_start),
                "orders": _int(getattr(row, "orders", 0)),
                "units": _int(getattr(row, "units", 0)),
                "revenue": _money(getattr(row, "revenue", 0)),
                "profit": _money(getattr(row, "profit", 0)),
                "outcome_count": outcome_count,
                "late_count": late_count,
                "late_shipping_rate": _rate(late_count, outcome_count),
            }
        )
    return rows


def _region_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    grouped = (
        frame.groupby("order_region", dropna=False)
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            outcome_count=("outcome_count", "sum"),
            late_count=("late_count", "sum"),
        )
        .reset_index()
        .sort_values(["revenue", "order_region"], ascending=[False, True])
    )
    rows = []
    for row in grouped.itertuples(index=False):
        outcome_count = _int(row.outcome_count)
        late_count = _int(row.late_count)
        rows.append(
            {
                "order_region": row.order_region,
                "orders": _int(row.orders),
                "units": _int(row.units),
                "revenue": _money(row.revenue),
                "profit": _money(row.profit),
                "outcome_count": outcome_count,
                "late_count": late_count,
                "late_shipping_rate": _rate(late_count, outcome_count),
            }
        )
    return rows


def assemble_charts(
    snapshot: dict[str, Any],
    mode: pd.DataFrame,
    monthly_orders: pd.DataFrame,
    monthly_late: pd.DataFrame,
    region: pd.DataFrame,
    *,
    market: str | None,
    shipping_mode: str | None,
) -> dict[str, Any]:
    mode_view = _filter_frame(mode, market=market, shipping_mode=shipping_mode)
    monthly_orders_view = _filter_frame(
        monthly_orders, market=market, shipping_mode=shipping_mode
    )
    monthly_late_view = _filter_frame(
        monthly_late, market=market, shipping_mode=shipping_mode
    )
    region_view = _filter_frame(region, market=market, shipping_mode=None)
    return {
        "snapshot_at": snapshot["snapshot_at"],
        "market": market,
        "shipping_mode": shipping_mode,
        "snapshot_late_rate": snapshot["late_shipping_rate"],
        "late_by_mode": _mode_rows(mode_view),
        "duration_by_mode": _mode_rows(mode_view),
        "market_mode": _market_mode_rows(mode_view),
        "monthly": _monthly_rows(monthly_orders_view, monthly_late_view),
        "by_region": _region_rows(region_view),
    }


def fetch_charts(
    market: str | None = None,
    shipping_mode: str | None = None,
) -> dict[str, Any]:
    conn = _connect()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(SNAPSHOT_SQL)
                snapshot = cur.fetchone()
            except psycopg2.OperationalError as exc:
                raise WarehouseUnavailable(str(exc)) from exc
            except psycopg2.Error as exc:
                raise GoldNotPublished() from exc
            if snapshot is None:
                raise GoldNotPublished()
            snapshot_at = snapshot["snapshot_at"]
            try:
                cur.execute(
                    "SELECT 1 FROM gold.chart_publish WHERE snapshot_at = %s",
                    (snapshot_at,),
                )
                published = cur.fetchone()
            except psycopg2.Error as exc:
                raise ChartsNotPublished() from exc
            if published is None:
                raise ChartsNotPublished()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT market, shipping_mode, orders, units, revenue, profit,
                       outcome_count, late_count, duration_count,
                       scheduled_days_sum, real_days_sum,
                       slower_count, equal_count, faster_count
                FROM gold.chart_by_market_mode
                WHERE snapshot_at = %s
                """,
                (snapshot_at,),
            )
            mode = pd.DataFrame(cur.fetchall())
            cur.execute(
                """
                SELECT month_start, market, shipping_mode, orders, units, revenue, profit
                FROM gold.chart_monthly_orders
                WHERE snapshot_at = %s
                """,
                (snapshot_at,),
            )
            monthly_orders = pd.DataFrame(cur.fetchall())
            cur.execute(
                """
                SELECT month_start, market, shipping_mode, outcome_count, late_count
                FROM gold.chart_monthly_late
                WHERE snapshot_at = %s
                """,
                (snapshot_at,),
            )
            monthly_late = pd.DataFrame(cur.fetchall())
            cur.execute(
                """
                SELECT market, order_region, orders, units, revenue, profit,
                       outcome_count, late_count
                FROM gold.chart_by_region
                WHERE snapshot_at = %s
                """,
                (snapshot_at,),
            )
            region = pd.DataFrame(cur.fetchall())
    finally:
        conn.close()
    return assemble_charts(
        dict(snapshot),
        mode,
        monthly_orders,
        monthly_late,
        region,
        market=market,
        shipping_mode=shipping_mode,
    )
