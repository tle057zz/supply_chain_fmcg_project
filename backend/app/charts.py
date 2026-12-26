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


def _missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        missing = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return bool(missing) if isinstance(missing, (bool, int)) else False


def _money(value: Any) -> Decimal:
    if _missing(value):
        return Decimal(0)
    return Decimal(str(value))


def _int(value: Any) -> int:
    if _missing(value):
        return 0
    return int(value)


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


def _as_date(value: Any) -> date | None:
    if _missing(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parsed = pd.to_datetime(value, errors="coerce")
    if _missing(parsed):
        return None
    return parsed.date()


def _filter_daily(
    frame: pd.DataFrame,
    *,
    market: str | None,
    shipping_mode: str | None,
    order_region: str | None,
    order_status: str | None,
    date_from: date | None,
    date_to: date | None,
) -> pd.DataFrame:
    if frame.empty:
        return frame
    view = _filter_frame(frame, market=market, shipping_mode=shipping_mode)
    if order_region is not None and "order_region" in view.columns:
        view = view[view["order_region"] == order_region]
    if order_status is not None and "order_status" in view.columns:
        view = view[view["order_status"] == order_status]
    if date_from is not None or date_to is not None:
        dates = view["order_date"].map(_as_date)
        if date_from is not None:
            view = view[dates >= date_from]
            dates = dates.loc[view.index]
        if date_to is not None:
            view = view[dates <= date_to]
    return view


def _needs_daily_grain(
    *,
    order_region: str | None,
    order_status: str | None,
    date_from: date | None,
    date_to: date | None,
) -> bool:
    return any(
        value is not None
        for value in (order_region, order_status, date_from, date_to)
    )


def _mode_from_daily(frame: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "market",
        "shipping_mode",
        "orders",
        "units",
        "revenue",
        "profit",
        "outcome_count",
        "late_count",
        "duration_count",
        "scheduled_days_sum",
        "real_days_sum",
        "slower_count",
        "equal_count",
        "faster_count",
    ]
    if frame.empty:
        return pd.DataFrame(columns=columns)
    return (
        frame.groupby(["market", "shipping_mode"], dropna=False)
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
    )


def _region_from_daily(frame: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "market",
        "order_region",
        "orders",
        "units",
        "revenue",
        "profit",
        "outcome_count",
        "late_count",
    ]
    if frame.empty:
        return pd.DataFrame(columns=columns)
    return (
        frame.groupby(["market", "order_region"], dropna=False)
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            outcome_count=("outcome_count", "sum"),
            late_count=("late_count", "sum"),
        )
        .reset_index()
    )


def _monthly_from_daily(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    order_columns = [
        "month_start",
        "market",
        "shipping_mode",
        "orders",
        "units",
        "revenue",
        "profit",
    ]
    late_columns = [
        "month_start",
        "market",
        "shipping_mode",
        "outcome_count",
        "late_count",
    ]
    if frame.empty:
        return pd.DataFrame(columns=order_columns), pd.DataFrame(columns=late_columns)
    view = frame.copy()
    view["month_start"] = pd.to_datetime(view["order_date"]).dt.to_period("M").dt.to_timestamp()
    monthly_orders = (
        view.groupby(["month_start", "market", "shipping_mode"], dropna=False)
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
        )
        .reset_index()
    )
    monthly_late = (
        view.groupby(["month_start", "market", "shipping_mode"], dropna=False)
        .agg(outcome_count=("outcome_count", "sum"), late_count=("late_count", "sum"))
        .reset_index()
    )
    return monthly_orders, monthly_late


def _totals_from_mode(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {
            "orders": 0,
            "units": 0,
            "revenue": Decimal(0),
            "profit": Decimal(0),
            "outcome_count": 0,
            "late_count": 0,
            "late_shipping_rate": None,
        }
    outcome_count = _int(frame["outcome_count"].sum())
    late_count = _int(frame["late_count"].sum())
    return {
        "orders": _int(frame["orders"].sum()),
        "units": _int(frame["units"].sum()),
        "revenue": _money(frame["revenue"].sum()),
        "profit": _money(frame["profit"].sum()),
        "outcome_count": outcome_count,
        "late_count": late_count,
        "late_shipping_rate": _rate(late_count, outcome_count),
    }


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
    for column in ("orders", "units", "revenue", "profit", "outcome_count", "late_count"):
        if column in merged.columns:
            merged[column] = merged[column].fillna(0)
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
    order_region: str | None = None,
    order_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    daily: pd.DataFrame | None = None,
) -> dict[str, Any]:
    if _needs_daily_grain(
        order_region=order_region,
        order_status=order_status,
        date_from=date_from,
        date_to=date_to,
    ):
        if daily is None:
            raise ChartsNotPublished()
        daily_view = _filter_daily(
            daily,
            market=market,
            shipping_mode=shipping_mode,
            order_region=order_region,
            order_status=order_status,
            date_from=date_from,
            date_to=date_to,
        )
        mode_view = _mode_from_daily(daily_view)
        monthly_orders_view, monthly_late_view = _monthly_from_daily(daily_view)
        region_view = _region_from_daily(daily_view)
    else:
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
        "order_region": order_region,
        "order_status": order_status,
        "date_from": date_from,
        "date_to": date_to,
        "snapshot_late_rate": snapshot["late_shipping_rate"],
        "totals": _totals_from_mode(mode_view),
        "late_by_mode": _mode_rows(mode_view),
        "duration_by_mode": _mode_rows(mode_view),
        "market_mode": _market_mode_rows(mode_view),
        "monthly": _monthly_rows(monthly_orders_view, monthly_late_view),
        "by_region": _region_rows(region_view),
    }


def fetch_charts(
    market: str | None = None,
    shipping_mode: str | None = None,
    order_region: str | None = None,
    order_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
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
            daily = pd.DataFrame()
            if _needs_daily_grain(
                order_region=order_region,
                order_status=order_status,
                date_from=date_from,
                date_to=date_to,
            ):
                try:
                    cur.execute(
                        """
                        SELECT order_date, market, shipping_mode, order_region,
                               order_status, orders, units, revenue, profit,
                               outcome_count, late_count, duration_count,
                               scheduled_days_sum, real_days_sum,
                               slower_count, equal_count, faster_count
                        FROM gold.chart_daily
                        WHERE snapshot_at = %s
                        """,
                        (snapshot_at,),
                    )
                    daily = pd.DataFrame(cur.fetchall())
                except psycopg2.Error as exc:
                    raise ChartsNotPublished() from exc
                if daily.empty and _int(snapshot["orders"]) > 0:
                    raise ChartsNotPublished()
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
        order_region=order_region,
        order_status=order_status,
        date_from=date_from,
        date_to=date_to,
        daily=daily if not daily.empty else None,
    )
