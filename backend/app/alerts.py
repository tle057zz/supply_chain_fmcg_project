"""Read published business alerts. Does not recompute them."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.errors import UndefinedTable
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.orders import GoldNotPublished


class AlertsNotPublished(Exception):
    """The business-alert table is not in the warehouse yet."""


def fetch_alerts() -> dict[str, Any]:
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
                        alert_id,
                        detected_at,
                        metric,
                        scope,
                        baseline_rate,
                        observed_rate,
                        baseline_outcome_count,
                        observed_outcome_count,
                        baseline_late_count,
                        observed_late_count,
                        severity,
                        batch_id,
                        threshold_rule,
                        min_sample_size
                    FROM gold.business_alerts
                    WHERE snapshot_at = %s
                    ORDER BY (observed_rate - baseline_rate) DESC, scope, alert_id
                    """,
                    (snapshot_at,),
                )
                rows = cur.fetchall()
            except UndefinedTable as exc:
                raise AlertsNotPublished() from exc
    finally:
        conn.close()

    alerts = []
    for row in rows:
        alerts.append(
            {
                "alert_id": int(row["alert_id"]),
                "detected_at": row["detected_at"],
                "metric": row["metric"],
                "scope": row["scope"],
                "baseline_rate": Decimal(row["baseline_rate"]),
                "observed_rate": Decimal(row["observed_rate"]),
                "baseline_outcome_count": int(row["baseline_outcome_count"]),
                "observed_outcome_count": int(row["observed_outcome_count"]),
                "baseline_late_count": int(row["baseline_late_count"]),
                "observed_late_count": int(row["observed_late_count"]),
                "severity": row["severity"],
                "batch_id": row["batch_id"],
                "threshold_rule": row["threshold_rule"],
                "min_sample_size": int(row["min_sample_size"]),
            }
        )
    return {"snapshot_at": snapshot_at, "total": len(alerts), "alerts": alerts}
