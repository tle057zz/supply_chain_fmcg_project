"""Read published late-shipping risk scores. Does not recompute them."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.orders import GoldNotPublished


class ScoresNotPublished(Exception):
    """The current Gold snapshot has no delivery-risk publish row."""


def _money(value: Any) -> Decimal:
    return Decimal(value)


def _rate(value: Any) -> Decimal:
    return Decimal(value)


def fetch_delivery_risk(
    *,
    market: str | None = None,
    shipping_mode: str | None = None,
    order_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    above_threshold: bool | None = None,
    order_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute("SELECT snapshot_at FROM gold.current_snapshot")
                snapshot = cur.fetchone()
            except psycopg2.Error as exc:
                raise GoldNotPublished() from exc
            if snapshot is None or snapshot["snapshot_at"] is None:
                raise GoldNotPublished()
            snapshot_at = snapshot["snapshot_at"]
            try:
                cur.execute(
                    """
                    SELECT
                        model_version,
                        min_sample_size,
                        threshold_rule,
                        threshold_rate
                    FROM gold.delivery_risk_publish
                    WHERE snapshot_at = %s
                    """,
                    (snapshot_at,),
                )
                header = cur.fetchone()
            except psycopg2.Error as exc:
                raise ScoresNotPublished() from exc
            if header is None:
                raise ScoresNotPublished()

            clauses = ["r.snapshot_at = %s"]
            params: list[Any] = [snapshot_at]
            if market is not None:
                clauses.append("r.market = %s")
                params.append(market)
            if shipping_mode is not None:
                clauses.append("r.shipping_mode = %s")
                params.append(shipping_mode)
            if order_status is not None:
                clauses.append("o.order_status = %s")
                params.append(order_status)
            if date_from is not None:
                clauses.append("o.order_date_key >= %s")
                params.append(date_from)
            if date_to is not None:
                clauses.append("o.order_date_key <= %s")
                params.append(date_to)
            if above_threshold is not None:
                clauses.append("r.above_threshold = %s")
                params.append(above_threshold)
            if order_id is not None:
                clauses.append("r.order_id = %s")
                params.append(order_id)
            where = " AND ".join(clauses)
            from_sql = """
                FROM gold.feature_delivery_risk r
                JOIN gold.fact_orders o ON o.order_id = r.order_id
            """
            cur.execute(
                f"""
                SELECT
                    count(*)::integer AS total,
                    count(*) FILTER (WHERE r.above_threshold)::integer AS above_threshold_total
                {from_sql}
                WHERE {where}
                """,
                params,
            )
            counts = cur.fetchone()
            cur.execute(
                f"""
                SELECT
                    r.order_id,
                    o.order_date_key,
                    r.market,
                    r.shipping_mode,
                    r.revenue,
                    r.risk_score,
                    r.baseline_scope,
                    r.baseline_outcome_count,
                    r.baseline_late_count,
                    r.above_threshold
                {from_sql}
                WHERE {where}
                ORDER BY r.risk_score DESC, r.revenue DESC, r.order_id ASC
                LIMIT %s OFFSET %s
                """,
                [*params, limit, offset],
            )
            predictions = [
                {
                    "order_id": int(row["order_id"]),
                    "order_date": row["order_date_key"],
                    "market": row["market"],
                    "shipping_mode": row["shipping_mode"],
                    "revenue": _money(row["revenue"]),
                    "risk_score": _rate(row["risk_score"]),
                    "baseline_scope": row["baseline_scope"],
                    "baseline_outcome_count": int(row["baseline_outcome_count"]),
                    "baseline_late_count": int(row["baseline_late_count"]),
                    "above_threshold": bool(row["above_threshold"]),
                }
                for row in cur.fetchall()
            ]
    finally:
        conn.close()
    return {
        "snapshot_at": snapshot_at,
        "model_version": header["model_version"],
        "min_sample_size": int(header["min_sample_size"]),
        "threshold_rule": header["threshold_rule"],
        "threshold_rate": _rate(header["threshold_rate"]),
        "total": int(counts["total"]),
        "above_threshold_total": int(counts["above_threshold_total"]),
        "limit": limit,
        "offset": offset,
        "predictions": predictions,
    }
