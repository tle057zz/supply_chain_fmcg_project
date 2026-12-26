#!/usr/bin/env python3
"""Publish chart grains from the current Gold snapshot with pandas.

Reads gold.fact_orders, gold.fact_order_items, and gold.fact_shipping_outcomes.
Writes market × mode, monthly, and region tables for the current snapshot_at.
A second publish for the same snapshot replaces those rows.

Examples:
  python3 pipelines/gold/publish_chart_metrics.py
  python3 pipelines/gold/publish_chart_metrics.py --check
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

GOLD_DIR = Path(__file__).resolve().parent
DDL_CHARTS = GOLD_DIR / "008_gold_charts.sql"
RATE_SCALE = Decimal("0.00000001")
UNKNOWN = "UNKNOWN"

CHART_TABLES = (
    "gold.chart_by_market_mode",
    "gold.chart_monthly_orders",
    "gold.chart_monthly_late",
    "gold.chart_by_region",
    "gold.chart_daily",
    "gold.chart_publish",
)


class SnapshotNotPublished(Exception):
    """gold.current_snapshot has no row."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_CHARTS.read_text(encoding="utf-8"))
    conn.commit()


def _rate(late_count: int, outcome_count: int) -> Decimal | None:
    if outcome_count <= 0:
        return None
    return (Decimal(late_count) / Decimal(outcome_count)).quantize(
        RATE_SCALE, rounding=ROUND_HALF_UP
    )


def _money(value: Any) -> Decimal:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return Decimal("0")
    return Decimal(str(value))


def _int(value: Any) -> int:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0
    return int(value)


def _label(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return UNKNOWN
    text = str(value).strip()
    return text or UNKNOWN


def current_snapshot(conn) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute(
                """
                SELECT snapshot_at, orders, units, revenue, profit,
                       outcome_count, late_count, late_shipping_rate
                FROM gold.current_snapshot
                """
            )
        except psycopg2.Error as exc:
            raise SnapshotNotPublished("Gold snapshot is not published.") from exc
        row = cur.fetchone()
    if row is None:
        raise SnapshotNotPublished("Gold snapshot is not published.")
    return dict(row)


def _read_frame(conn, sql: str) -> pd.DataFrame:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return pd.DataFrame(rows)


def load_frames(conn) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    orders = _read_frame(
        conn,
        """
        SELECT order_id, order_date_key, shipping_mode, market, order_region,
               order_status, units, revenue, profit
        FROM gold.fact_orders
        """,
    )
    items = _read_frame(
        conn,
        """
        SELECT order_id, shipping_mode, order_item_quantity,
               order_item_total, order_profit
        FROM gold.fact_order_items
        """,
    )
    outcomes = _read_frame(
        conn,
        """
        SELECT order_id, shipping_date_key, shipping_mode,
               days_for_shipment_scheduled, days_for_shipping_real,
               late_delivery_risk
        FROM gold.fact_shipping_outcomes
        """,
    )
    return orders, items, outcomes


def build_chart_frames(
    orders: pd.DataFrame,
    items: pd.DataFrame,
    outcomes: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    orders = orders.copy()
    items = items.copy()
    outcomes = outcomes.copy()

    if orders.empty:
        orders = pd.DataFrame(
            columns=[
                "order_id",
                "order_date_key",
                "shipping_mode",
                "market",
                "order_region",
                "order_status",
                "units",
                "revenue",
                "profit",
            ]
        )
    if "order_status" not in orders.columns:
        orders["order_status"] = UNKNOWN
    orders["market"] = orders["market"].map(_label)
    orders["shipping_mode"] = orders["shipping_mode"].map(_label)
    orders["order_region"] = orders["order_region"].map(_label)
    orders["order_status"] = orders["order_status"].map(_label)
    orders["order_date_key"] = pd.to_datetime(orders["order_date_key"])

    if items.empty:
        items = pd.DataFrame(
            columns=[
                "order_id",
                "shipping_mode",
                "order_item_quantity",
                "order_item_total",
                "order_profit",
            ]
        )
    items["shipping_mode"] = items["shipping_mode"].map(_label)
    item_orders = items.merge(
        orders[["order_id", "market", "order_region", "order_status", "order_date_key"]],
        on="order_id",
        how="left",
    )
    item_orders["market"] = item_orders["market"].map(_label)
    item_orders["order_region"] = item_orders["order_region"].map(_label)
    item_orders["order_status"] = item_orders["order_status"].map(_label)

    if outcomes.empty:
        outcomes = pd.DataFrame(
            columns=[
                "order_id",
                "shipping_date_key",
                "shipping_mode",
                "days_for_shipment_scheduled",
                "days_for_shipping_real",
                "late_delivery_risk",
            ]
        )
    outcomes["shipping_mode"] = outcomes["shipping_mode"].map(_label)
    outcomes = outcomes.merge(
        orders[["order_id", "market", "order_region", "order_status", "order_date_key"]],
        on="order_id",
        how="left",
    )
    outcomes["market"] = outcomes["market"].map(_label)
    outcomes["order_region"] = outcomes["order_region"].map(_label)
    outcomes["order_status"] = outcomes["order_status"].map(_label)
    if "order_date_key" not in outcomes.columns:
        outcomes["order_date_key"] = pd.NaT
    outcomes["order_date_key"] = pd.to_datetime(outcomes["order_date_key"])
    outcomes["late_delivery_risk"] = outcomes["late_delivery_risk"].fillna(False).astype(bool)
    outcomes["shipping_date_key"] = pd.to_datetime(outcomes["shipping_date_key"])

    order_counts = (
        orders.groupby(["market", "shipping_mode"], dropna=False)
        .agg(orders=("order_id", "nunique"))
        .reset_index()
    )
    commercial_items = (
        item_orders.groupby(["market", "shipping_mode"], dropna=False)
        .agg(
            units=("order_item_quantity", "sum"),
            revenue=("order_item_total", "sum"),
            profit=("order_profit", "sum"),
        )
        .reset_index()
    )
    commercial = order_counts.merge(
        commercial_items, on=["market", "shipping_mode"], how="outer"
    )
    commercial["orders"] = commercial["orders"].fillna(0).astype(int)
    commercial["units"] = commercial["units"].fillna(0)
    commercial["revenue"] = commercial["revenue"].fillna(0)
    commercial["profit"] = commercial["profit"].fillna(0)

    duration = outcomes.dropna(
        subset=["days_for_shipment_scheduled", "days_for_shipping_real"]
    ).copy()
    duration["scheduled"] = duration["days_for_shipment_scheduled"].astype(float)
    duration["real"] = duration["days_for_shipping_real"].astype(float)
    duration["slower"] = duration["real"] > duration["scheduled"]
    duration["equal"] = duration["real"] == duration["scheduled"]
    duration["faster"] = duration["real"] < duration["scheduled"]

    shipping = (
        outcomes.groupby(["market", "shipping_mode"], dropna=False)
        .agg(
            outcome_count=("order_id", "size"),
            late_count=("late_delivery_risk", "sum"),
        )
        .reset_index()
    )
    duration_mode = (
        duration.groupby(["market", "shipping_mode"], dropna=False)
        .agg(
            duration_count=("order_id", "size"),
            scheduled_days_sum=("scheduled", "sum"),
            real_days_sum=("real", "sum"),
            slower_count=("slower", "sum"),
            equal_count=("equal", "sum"),
            faster_count=("faster", "sum"),
        )
        .reset_index()
    )

    mode = commercial.merge(shipping, on=["market", "shipping_mode"], how="outer")
    mode = mode.merge(duration_mode, on=["market", "shipping_mode"], how="outer")
    for column in (
        "orders",
        "units",
        "outcome_count",
        "late_count",
        "duration_count",
        "slower_count",
        "equal_count",
        "faster_count",
    ):
        mode[column] = mode[column].fillna(0).astype(int)
    for column in ("revenue", "profit", "scheduled_days_sum", "real_days_sum"):
        mode[column] = mode[column].fillna(0)
    mode["late_shipping_rate"] = [
        _rate(int(late), int(total))
        for late, total in zip(mode["late_count"], mode["outcome_count"], strict=True)
    ]

    orders["month_start"] = orders["order_date_key"].dt.to_period("M").dt.to_timestamp()
    item_orders["month_start"] = item_orders["order_date_key"].dt.to_period("M").dt.to_timestamp()
    monthly_order_counts = (
        orders.dropna(subset=["month_start"])
        .groupby(["month_start", "market", "shipping_mode"], dropna=False)
        .agg(orders=("order_id", "nunique"))
        .reset_index()
    )
    monthly_order_items = (
        item_orders.dropna(subset=["month_start"])
        .groupby(["month_start", "market", "shipping_mode"], dropna=False)
        .agg(
            units=("order_item_quantity", "sum"),
            revenue=("order_item_total", "sum"),
            profit=("order_profit", "sum"),
        )
        .reset_index()
    )
    monthly_orders = monthly_order_counts.merge(
        monthly_order_items,
        on=["month_start", "market", "shipping_mode"],
        how="outer",
    )
    monthly_orders["orders"] = monthly_orders["orders"].fillna(0).astype(int)
    monthly_orders["units"] = monthly_orders["units"].fillna(0)
    monthly_orders["revenue"] = monthly_orders["revenue"].fillna(0)
    monthly_orders["profit"] = monthly_orders["profit"].fillna(0)

    outcomes["month_start"] = outcomes["shipping_date_key"].dt.to_period("M").dt.to_timestamp()
    monthly_late = (
        outcomes.dropna(subset=["month_start"])
        .groupby(["month_start", "market", "shipping_mode"], dropna=False)
        .agg(
            outcome_count=("order_id", "size"),
            late_count=("late_delivery_risk", "sum"),
        )
        .reset_index()
    )
    monthly_late["late_count"] = monthly_late["late_count"].astype(int)
    monthly_late["outcome_count"] = monthly_late["outcome_count"].astype(int)
    monthly_late["late_shipping_rate"] = [
        _rate(int(late), int(total))
        for late, total in zip(
            monthly_late["late_count"], monthly_late["outcome_count"], strict=True
        )
    ]

    region_order_counts = (
        orders.groupby(["market", "order_region"], dropna=False)
        .agg(orders=("order_id", "nunique"))
        .reset_index()
    )
    region_order_items = (
        item_orders.groupby(["market", "order_region"], dropna=False)
        .agg(
            units=("order_item_quantity", "sum"),
            revenue=("order_item_total", "sum"),
            profit=("order_profit", "sum"),
        )
        .reset_index()
    )
    region_orders = region_order_counts.merge(
        region_order_items, on=["market", "order_region"], how="outer"
    )
    region_orders["orders"] = region_orders["orders"].fillna(0).astype(int)
    region_orders["units"] = region_orders["units"].fillna(0)
    region_orders["revenue"] = region_orders["revenue"].fillna(0)
    region_orders["profit"] = region_orders["profit"].fillna(0)
    region_late = (
        outcomes.groupby(["market", "order_region"], dropna=False)
        .agg(
            outcome_count=("order_id", "size"),
            late_count=("late_delivery_risk", "sum"),
        )
        .reset_index()
    )
    region = region_orders.merge(region_late, on=["market", "order_region"], how="outer")
    for column in ("orders", "units", "outcome_count", "late_count"):
        region[column] = region[column].fillna(0).astype(int)
    for column in ("revenue", "profit"):
        region[column] = region[column].fillna(0)
    region["late_shipping_rate"] = [
        _rate(int(late), int(total))
        for late, total in zip(region["late_count"], region["outcome_count"], strict=True)
    ]

    daily_keys = ["order_date", "market", "shipping_mode", "order_region", "order_status"]
    orders["order_date"] = orders["order_date_key"].dt.date
    item_orders["order_date"] = item_orders["order_date_key"].dt.date
    outcomes["order_date"] = outcomes["order_date_key"].dt.date
    duration["order_date"] = duration["order_date_key"].dt.date
    daily_order_counts = (
        orders.dropna(subset=["order_date"])
        .groupby(daily_keys, dropna=False)
        .agg(orders=("order_id", "nunique"))
        .reset_index()
    )
    daily_order_items = (
        item_orders.dropna(subset=["order_date"])
        .groupby(daily_keys, dropna=False)
        .agg(
            units=("order_item_quantity", "sum"),
            revenue=("order_item_total", "sum"),
            profit=("order_profit", "sum"),
        )
        .reset_index()
    )
    daily_orders = daily_order_counts.merge(daily_order_items, on=daily_keys, how="outer")
    daily_orders["orders"] = daily_orders["orders"].fillna(0).astype(int)
    daily_orders["units"] = daily_orders["units"].fillna(0)
    daily_orders["revenue"] = daily_orders["revenue"].fillna(0)
    daily_orders["profit"] = daily_orders["profit"].fillna(0)
    daily_late = (
        outcomes.dropna(subset=["order_date"])
        .groupby(daily_keys, dropna=False)
        .agg(
            outcome_count=("order_id", "size"),
            late_count=("late_delivery_risk", "sum"),
        )
        .reset_index()
    )
    daily_duration = (
        duration.dropna(subset=["order_date"])
        .groupby(daily_keys, dropna=False)
        .agg(
            duration_count=("order_id", "size"),
            scheduled_days_sum=("scheduled", "sum"),
            real_days_sum=("real", "sum"),
            slower_count=("slower", "sum"),
            equal_count=("equal", "sum"),
            faster_count=("faster", "sum"),
        )
        .reset_index()
    )
    daily = daily_orders.merge(daily_late, on=daily_keys, how="outer")
    daily = daily.merge(daily_duration, on=daily_keys, how="outer")
    for column in (
        "orders",
        "units",
        "outcome_count",
        "late_count",
        "duration_count",
        "slower_count",
        "equal_count",
        "faster_count",
    ):
        daily[column] = daily[column].fillna(0).astype(int)
    for column in ("revenue", "profit", "scheduled_days_sum", "real_days_sum"):
        daily[column] = daily[column].fillna(0)
    daily["late_shipping_rate"] = [
        _rate(int(late), int(total))
        for late, total in zip(daily["late_count"], daily["outcome_count"], strict=True)
    ]

    return {
        "mode": mode.sort_values(["market", "shipping_mode"]).reset_index(drop=True),
        "monthly_orders": monthly_orders.sort_values(
            ["month_start", "market", "shipping_mode"]
        ).reset_index(drop=True),
        "monthly_late": monthly_late.sort_values(
            ["month_start", "market", "shipping_mode"]
        ).reset_index(drop=True),
        "region": region.sort_values(["market", "order_region"]).reset_index(drop=True),
        "daily": daily.sort_values(daily_keys).reset_index(drop=True),
    }


def _replace_table(cur, table: str, columns: list[str], rows: list[tuple[Any, ...]]) -> None:
    cur.execute(f"DELETE FROM {table}")
    if not rows:
        return
    execute_values(
        cur,
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s",
        rows,
    )


def publish_chart_metrics(conn) -> dict[str, Any]:
    snapshot = current_snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    orders, items, outcomes = load_frames(conn)
    frames = build_chart_frames(orders, items, outcomes)

    mode_rows = [
        (
            snapshot_at,
            row.market,
            row.shipping_mode,
            _int(row.orders),
            _int(row.units),
            _money(row.revenue),
            _money(row.profit),
            _int(row.outcome_count),
            _int(row.late_count),
            row.late_shipping_rate,
            _int(row.duration_count),
            _money(row.scheduled_days_sum),
            _money(row.real_days_sum),
            _int(row.slower_count),
            _int(row.equal_count),
            _int(row.faster_count),
        )
        for row in frames["mode"].itertuples(index=False)
    ]
    monthly_order_rows = [
        (
            snapshot_at,
            pd.Timestamp(row.month_start).date(),
            row.market,
            row.shipping_mode,
            _int(row.orders),
            _int(row.units),
            _money(row.revenue),
            _money(row.profit),
        )
        for row in frames["monthly_orders"].itertuples(index=False)
    ]
    monthly_late_rows = [
        (
            snapshot_at,
            pd.Timestamp(row.month_start).date(),
            row.market,
            row.shipping_mode,
            _int(row.outcome_count),
            _int(row.late_count),
            row.late_shipping_rate,
        )
        for row in frames["monthly_late"].itertuples(index=False)
    ]
    region_rows = [
        (
            snapshot_at,
            row.market,
            row.order_region,
            _int(row.orders),
            _int(row.units),
            _money(row.revenue),
            _money(row.profit),
            _int(row.outcome_count),
            _int(row.late_count),
            row.late_shipping_rate,
        )
        for row in frames["region"].itertuples(index=False)
    ]
    daily_rows = [
        (
            snapshot_at,
            row.order_date,
            row.market,
            row.shipping_mode,
            row.order_region,
            row.order_status,
            _int(row.orders),
            _int(row.units),
            _money(row.revenue),
            _money(row.profit),
            _int(row.outcome_count),
            _int(row.late_count),
            row.late_shipping_rate,
            _int(row.duration_count),
            _money(row.scheduled_days_sum),
            _money(row.real_days_sum),
            _int(row.slower_count),
            _int(row.equal_count),
            _int(row.faster_count),
        )
        for row in frames["daily"].itertuples(index=False)
    ]

    with conn.cursor() as cur:
        _replace_table(
            cur,
            "gold.chart_by_market_mode",
            [
                "snapshot_at",
                "market",
                "shipping_mode",
                "orders",
                "units",
                "revenue",
                "profit",
                "outcome_count",
                "late_count",
                "late_shipping_rate",
                "duration_count",
                "scheduled_days_sum",
                "real_days_sum",
                "slower_count",
                "equal_count",
                "faster_count",
            ],
            mode_rows,
        )
        _replace_table(
            cur,
            "gold.chart_monthly_orders",
            [
                "snapshot_at",
                "month_start",
                "market",
                "shipping_mode",
                "orders",
                "units",
                "revenue",
                "profit",
            ],
            monthly_order_rows,
        )
        _replace_table(
            cur,
            "gold.chart_monthly_late",
            [
                "snapshot_at",
                "month_start",
                "market",
                "shipping_mode",
                "outcome_count",
                "late_count",
                "late_shipping_rate",
            ],
            monthly_late_rows,
        )
        _replace_table(
            cur,
            "gold.chart_by_region",
            [
                "snapshot_at",
                "market",
                "order_region",
                "orders",
                "units",
                "revenue",
                "profit",
                "outcome_count",
                "late_count",
                "late_shipping_rate",
            ],
            region_rows,
        )
        _replace_table(
            cur,
            "gold.chart_daily",
            [
                "snapshot_at",
                "order_date",
                "market",
                "shipping_mode",
                "order_region",
                "order_status",
                "orders",
                "units",
                "revenue",
                "profit",
                "outcome_count",
                "late_count",
                "late_shipping_rate",
                "duration_count",
                "scheduled_days_sum",
                "real_days_sum",
                "slower_count",
                "equal_count",
                "faster_count",
            ],
            daily_rows,
        )
        cur.execute("DELETE FROM gold.chart_publish")
        cur.execute(
            """
            INSERT INTO gold.chart_publish (
                snapshot_at, published_at, mode_rows,
                monthly_order_rows, monthly_late_rows, region_rows, daily_rows
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                snapshot_at,
                utc_now(),
                len(mode_rows),
                len(monthly_order_rows),
                len(monthly_late_rows),
                len(region_rows),
                len(daily_rows),
            ),
        )

    return {
        "snapshot_at": snapshot_at,
        "mode_rows": len(mode_rows),
        "monthly_order_rows": len(monthly_order_rows),
        "monthly_late_rows": len(monthly_late_rows),
        "region_rows": len(region_rows),
        "daily_rows": len(daily_rows),
    }


def charts_published(conn) -> bool:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                SELECT 1
                FROM gold.chart_publish p
                JOIN gold.current_snapshot s ON s.snapshot_at = p.snapshot_at
                WHERE p.daily_rows IS NOT NULL
                """
            )
        except psycopg2.Error:
            conn.rollback()
            return False
        return cur.fetchone() is not None


def _signature(conn) -> tuple[Any, ...]:
    with conn.cursor() as cur:
        counts = []
        for table in CHART_TABLES:
            cur.execute(f"SELECT count(*)::bigint FROM {table}")
            counts.append(int(cur.fetchone()[0]))
        cur.execute(
            """
            SELECT coalesce(sum(orders), 0), coalesce(sum(revenue), 0),
                   coalesce(sum(outcome_count), 0), coalesce(sum(late_count), 0)
            FROM gold.chart_by_market_mode
            """
        )
        totals = cur.fetchone()
    return (*counts, *totals)


def verify_chart_metrics(conn) -> list[str]:
    errors: list[str] = []
    snapshot = current_snapshot(conn)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT
                coalesce(sum(orders), 0)::bigint AS orders,
                coalesce(sum(units), 0)::bigint AS units,
                coalesce(sum(revenue), 0) AS revenue,
                coalesce(sum(profit), 0) AS profit,
                coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
                coalesce(sum(late_count), 0)::bigint AS late_count
            FROM gold.chart_by_market_mode
            WHERE snapshot_at = %s
            """,
            (snapshot["snapshot_at"],),
        )
        mode = dict(cur.fetchone())
        cur.execute(
            """
            SELECT coalesce(sum(orders), 0)::bigint AS orders,
                   coalesce(sum(revenue), 0) AS revenue
            FROM gold.chart_monthly_orders
            WHERE snapshot_at = %s
            """,
            (snapshot["snapshot_at"],),
        )
        monthly_orders = dict(cur.fetchone())
        cur.execute(
            """
            SELECT coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
                   coalesce(sum(late_count), 0)::bigint AS late_count
            FROM gold.chart_monthly_late
            WHERE snapshot_at = %s
            """,
            (snapshot["snapshot_at"],),
        )
        monthly_late = dict(cur.fetchone())
        cur.execute(
            """
            SELECT coalesce(sum(orders), 0)::bigint AS orders,
                   coalesce(sum(revenue), 0) AS revenue,
                   coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
                   coalesce(sum(late_count), 0)::bigint AS late_count
            FROM gold.chart_by_region
            WHERE snapshot_at = %s
            """,
            (snapshot["snapshot_at"],),
        )
        region = dict(cur.fetchone())
        cur.execute(
            """
            SELECT coalesce(sum(orders), 0)::bigint AS orders,
                   coalesce(sum(units), 0)::bigint AS units,
                   coalesce(sum(revenue), 0) AS revenue,
                   coalesce(sum(profit), 0) AS profit,
                   coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
                   coalesce(sum(late_count), 0)::bigint AS late_count
            FROM gold.chart_daily
            WHERE snapshot_at = %s
            """,
            (snapshot["snapshot_at"],),
        )
        daily = dict(cur.fetchone())

    if int(mode["orders"]) != int(snapshot["orders"]):
        errors.append("chart_by_market_mode orders do not match kpi_totals.")
    if int(mode["units"]) != int(snapshot["units"]):
        errors.append("chart_by_market_mode units do not match kpi_totals.")
    if Decimal(mode["revenue"]) != Decimal(snapshot["revenue"]):
        errors.append("chart_by_market_mode revenue does not match kpi_totals.")
    if Decimal(mode["profit"]) != Decimal(snapshot["profit"]):
        errors.append("chart_by_market_mode profit does not match kpi_totals.")
    if int(mode["outcome_count"]) != int(snapshot["outcome_count"]):
        errors.append("chart_by_market_mode outcomes do not match kpi_totals.")
    if int(mode["late_count"]) != int(snapshot["late_count"]):
        errors.append("chart_by_market_mode late_count does not match kpi_totals.")
    if int(monthly_orders["orders"]) != int(snapshot["orders"]):
        errors.append("chart_monthly_orders orders do not match kpi_totals.")
    if Decimal(monthly_orders["revenue"]) != Decimal(snapshot["revenue"]):
        errors.append("chart_monthly_orders revenue does not match kpi_totals.")
    if int(monthly_late["outcome_count"]) != int(snapshot["outcome_count"]):
        errors.append("chart_monthly_late outcomes do not match kpi_totals.")
    if int(monthly_late["late_count"]) != int(snapshot["late_count"]):
        errors.append("chart_monthly_late late_count does not match kpi_totals.")
    if int(region["orders"]) != int(snapshot["orders"]):
        errors.append("chart_by_region orders do not match kpi_totals.")
    if Decimal(region["revenue"]) != Decimal(snapshot["revenue"]):
        errors.append("chart_by_region revenue does not match kpi_totals.")
    if int(region["outcome_count"]) != int(snapshot["outcome_count"]):
        errors.append("chart_by_region outcomes do not match kpi_totals.")
    if int(region["late_count"]) != int(snapshot["late_count"]):
        errors.append("chart_by_region late_count does not match kpi_totals.")
    if int(daily["orders"]) != int(snapshot["orders"]):
        errors.append("chart_daily orders do not match kpi_totals.")
    if int(daily["units"]) != int(snapshot["units"]):
        errors.append("chart_daily units do not match kpi_totals.")
    if Decimal(daily["revenue"]) != Decimal(snapshot["revenue"]):
        errors.append("chart_daily revenue does not match kpi_totals.")
    if Decimal(daily["profit"]) != Decimal(snapshot["profit"]):
        errors.append("chart_daily profit does not match kpi_totals.")
    if int(daily["outcome_count"]) != int(snapshot["outcome_count"]):
        errors.append("chart_daily outcomes do not match kpi_totals.")
    if int(daily["late_count"]) != int(snapshot["late_count"]):
        errors.append("chart_daily late_count does not match kpi_totals.")
    return errors


def format_summary(summary: dict[str, Any]) -> str:
    snap = summary["snapshot_at"]
    snap_s = snap.isoformat() if hasattr(snap, "isoformat") else str(snap)
    return (
        f"snapshot_at={snap_s}  "
        f"mode_rows={summary['mode_rows']}  "
        f"monthly_order_rows={summary['monthly_order_rows']}  "
        f"monthly_late_rows={summary['monthly_late_rows']}  "
        f"region_rows={summary['region_rows']}  "
        f"daily_rows={summary['daily_rows']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Publish, reconcile to kpi_totals, publish again, and require the same rows",
    )
    parser.add_argument("--env-file", type=Path, default=None)
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args(argv)

    from build_gold import DEFAULT_ENV, parse_db_env, redacted_host, resolve_dsn

    env_file = args.env_file or DEFAULT_ENV
    env = {} if args.dsn else parse_db_env(env_file)
    dsn = resolve_dsn(env, args.dsn)
    print(f"Connecting to {redacted_host(dsn)}")
    try:
        conn = psycopg2.connect(dsn, connect_timeout=20)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc

    try:
        conn.autocommit = False
        apply_ddl(conn)
        try:
            summary = publish_chart_metrics(conn)
        except SnapshotNotPublished as exc:
            conn.rollback()
            raise SystemExit(str(exc)) from exc
        print(f"action=published  {format_summary(summary)}")
        if not args.check:
            conn.commit()
            return 0

        errors = verify_chart_metrics(conn)
        signature = _signature(conn)
        publish_chart_metrics(conn)
        if _signature(conn) != signature:
            errors.append("Publishing the same snapshot a second time changed the chart rows.")
        errors.extend(verify_chart_metrics(conn))
        if errors:
            conn.rollback()
            print("chart metrics check failed:")
            for message in errors:
                print(f"  {message}")
            return 1
        conn.commit()
        print("chart metrics check ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
