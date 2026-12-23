"""Read published Gold orders. Does not recompute KPIs."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn

SNAPSHOT_SQL = "SELECT snapshot_at FROM gold.current_snapshot"

ORDER_COLUMNS = """
    order_id,
    order_date_key,
    customer_id,
    order_status,
    shipping_mode,
    market,
    order_region,
    order_country,
    item_count,
    units,
    revenue,
    profit,
    days_for_shipment_scheduled,
    source_batch_id
"""


class GoldNotPublished(Exception):
    """gold.current_snapshot has no row."""


class OrderNotFound(Exception):
    """The order is not in the published Gold facts."""


def _money(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)


def _order_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "order_id": int(row["order_id"]),
        "order_date": row["order_date_key"],
        "customer_id": None if row["customer_id"] is None else int(row["customer_id"]),
        "order_status": row["order_status"],
        "shipping_mode": row["shipping_mode"],
        "market": row["market"],
        "order_region": row["order_region"],
        "order_country": row["order_country"],
        "item_count": int(row["item_count"]),
        "units": int(row["units"]),
        "revenue": _money(row["revenue"]),
        "profit": _money(row["profit"]),
        "days_for_shipment_scheduled": row["days_for_shipment_scheduled"],
        "source_batch_id": row["source_batch_id"],
    }


def _where(
    market: str | None,
    shipping_mode: str | None,
    order_status: str | None,
    date_from: date | None,
    date_to: date | None,
    order_region: str | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if market is not None:
        clauses.append("market = %s")
        params.append(market)
    if shipping_mode is not None:
        clauses.append("shipping_mode = %s")
        params.append(shipping_mode)
    if order_region is not None:
        clauses.append("order_region = %s")
        params.append(order_region)
    if order_status is not None:
        clauses.append("order_status = %s")
        params.append(order_status)
    if date_from is not None:
        clauses.append("order_date_key >= %s")
        params.append(date_from)
    if date_to is not None:
        clauses.append("order_date_key <= %s")
        params.append(date_to)
    if not clauses:
        return "", params
    return " WHERE " + " AND ".join(clauses), params


def _connect():
    dsn = load_dsn()
    try:
        return connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc


def _snapshot_at(cur) -> Any:
    try:
        cur.execute(SNAPSHOT_SQL)
        row = cur.fetchone()
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    except psycopg2.Error as exc:
        raise GoldNotPublished() from exc
    if row is None or row["snapshot_at"] is None:
        raise GoldNotPublished()
    return row["snapshot_at"]


def fetch_orders(
    *,
    market: str | None = None,
    shipping_mode: str | None = None,
    order_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    order_region: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    where, params = _where(
        market, shipping_mode, order_status, date_from, date_to, order_region
    )
    conn = _connect()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            snapshot_at = _snapshot_at(cur)
            cur.execute(f"SELECT count(*)::bigint AS total FROM gold.fact_orders{where}", params)
            total = int(cur.fetchone()["total"])
            cur.execute(
                f"""
                SELECT {ORDER_COLUMNS}
                FROM gold.fact_orders
                {where}
                ORDER BY order_date_key, order_id
                LIMIT %s OFFSET %s
                """,
                [*params, limit, offset],
            )
            orders = [_order_payload(dict(row)) for row in cur.fetchall()]
    finally:
        conn.close()
    return {
        "snapshot_at": snapshot_at,
        "total": total,
        "limit": limit,
        "offset": offset,
        "orders": orders,
    }


def fetch_order(order_id: int) -> dict[str, Any]:
    conn = _connect()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            snapshot_at = _snapshot_at(cur)
            cur.execute(
                f"""
                SELECT {ORDER_COLUMNS}
                FROM gold.fact_orders
                WHERE order_id = %s
                """,
                (order_id,),
            )
            order = cur.fetchone()
            if order is None:
                raise OrderNotFound()
            cur.execute(
                """
                SELECT
                    order_item_id,
                    product_card_id,
                    shipping_mode,
                    order_item_quantity,
                    order_item_total,
                    order_profit,
                    sales,
                    days_for_shipment_scheduled,
                    source_batch_id
                FROM gold.fact_order_items
                WHERE order_id = %s
                ORDER BY order_item_id
                """,
                (order_id,),
            )
            items = [
                {
                    "order_item_id": int(row["order_item_id"]),
                    "product_card_id": (
                        None
                        if row["product_card_id"] is None
                        else int(row["product_card_id"])
                    ),
                    "shipping_mode": row["shipping_mode"],
                    "order_item_quantity": row["order_item_quantity"],
                    "order_item_total": _money(row["order_item_total"]),
                    "order_profit": _money(row["order_profit"]),
                    "sales": _money(row["sales"]),
                    "days_for_shipment_scheduled": row["days_for_shipment_scheduled"],
                    "source_batch_id": row["source_batch_id"],
                }
                for row in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT
                    order_item_id,
                    shipping_date_key,
                    shipping_mode,
                    days_for_shipment_scheduled,
                    days_for_shipping_real,
                    delivery_status,
                    late_delivery_risk,
                    source_batch_id
                FROM gold.fact_shipping_outcomes
                WHERE order_id = %s
                ORDER BY order_item_id
                """,
                (order_id,),
            )
            outcomes = [
                {
                    "order_item_id": int(row["order_item_id"]),
                    "shipping_date": row["shipping_date_key"],
                    "shipping_mode": row["shipping_mode"],
                    "days_for_shipment_scheduled": row["days_for_shipment_scheduled"],
                    "days_for_shipping_real": row["days_for_shipping_real"],
                    "delivery_status": row["delivery_status"],
                    "late_delivery_risk": row["late_delivery_risk"],
                    "source_batch_id": row["source_batch_id"],
                }
                for row in cur.fetchall()
            ]
    finally:
        conn.close()
    return {
        "snapshot_at": snapshot_at,
        "order": _order_payload(dict(order)),
        "items": items,
        "outcomes": outcomes,
    }
