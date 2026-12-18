"""Store and read one recommendation per published alert.

The row copies the incident report. It does not divide late counts by
outcome counts, and it does not change shipping, orders, or prices.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.errors import UndefinedTable
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.incidents import build_incident_report
from backend.app.orders import GoldNotPublished

STATUS_PENDING = "pending_review"
GRAIN = "shipping_outcome"
RECOMMENDED_ACTIONS = (
    "Review the product categories and regions in the affected batch.",
    "Request fulfilment capacity information for this shipping scope.",
)
SAVED_ASSUMPTION = (
    "Recommended actions are proposals for a person to review. "
    "Saving this recommendation does not change shipping, orders, or prices."
)


class RecommendationsNotPublished(Exception):
    """The recommendation table is not in the warehouse yet."""


def recommendation_key(snapshot_at: datetime, scope: str) -> tuple[datetime, str]:
    """One recommendation for a snapshot and scope."""
    return (snapshot_at, scope)


def build_recommendation(
    alert: dict[str, Any],
    *,
    snapshot_at: datetime,
    run_id: int,
) -> dict[str, Any]:
    """Build the stored contract from the incident report. Does not write."""
    report = build_incident_report(alert, snapshot_at=snapshot_at, run_id=run_id)
    evidence = dict(report["evidence"])
    evidence["grain"] = GRAIN
    return {
        "alert_id": report["alert_id"],
        "snapshot_at": report["snapshot_at"],
        "run_id": report["run_id"],
        "scope": evidence["scope"],
        "metric": evidence["metric"],
        "title": report["title"],
        "severity": report["severity"],
        "summary": report["summary"],
        "evidence": [evidence],
        "hypotheses": report["hypotheses"],
        "recommended_actions": list(RECOMMENDED_ACTIONS),
        "assumptions": [*report["assumptions"], SAVED_ASSUMPTION],
        "status": STATUS_PENDING,
        "requires_human_approval": True,
    }


def _load_json(value: Any) -> Any:
    if isinstance(value, str):
        return json.loads(value)
    return value


def _evidence(item: dict[str, Any]) -> dict[str, Any]:
    recorded = dict(item)
    recorded["baseline_rate"] = Decimal(recorded["baseline_rate"])
    recorded["observed_rate"] = Decimal(recorded["observed_rate"])
    return recorded


def _row(row: dict[str, Any]) -> dict[str, Any]:
    evidence = [_evidence(item) for item in _load_json(row["evidence"])]
    return {
        "recommendation_id": int(row["recommendation_id"]),
        "alert_id": int(row["alert_id"]),
        "snapshot_at": row["snapshot_at"],
        "run_id": int(row["run_id"]),
        "scope": row["scope"],
        "metric": row["metric"],
        "title": row["title"],
        "severity": row["severity"],
        "summary": row["summary"],
        "evidence": evidence,
        "hypotheses": _load_json(row["hypotheses"]),
        "recommended_actions": _load_json(row["recommended_actions"]),
        "assumptions": _load_json(row["assumptions"]),
        "status": row["status"],
        "requires_human_approval": bool(row["requires_human_approval"]),
        "created_at": row["created_at"],
    }


def fetch_recommendations() -> dict[str, Any]:
    """Read recommendations stored for the current snapshot."""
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
                        recommendation_id,
                        alert_id,
                        snapshot_at,
                        run_id,
                        scope,
                        metric,
                        title,
                        severity,
                        summary,
                        evidence::text AS evidence,
                        hypotheses::text AS hypotheses,
                        recommended_actions::text AS recommended_actions,
                        assumptions::text AS assumptions,
                        status,
                        requires_human_approval,
                        created_at
                    FROM gold.ai_recommendations
                    WHERE snapshot_at = %s
                    ORDER BY scope, recommendation_id
                    """,
                    (snapshot_at,),
                )
                rows = cur.fetchall()
            except UndefinedTable as exc:
                raise RecommendationsNotPublished() from exc
    finally:
        conn.close()
    recommendations = [_row(dict(row)) for row in rows]
    return {
        "snapshot_at": snapshot_at,
        "total": len(recommendations),
        "recommendations": recommendations,
    }
