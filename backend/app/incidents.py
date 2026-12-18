"""Assemble an incident report from one published alert.

The report copies rates and counts from ``gold.business_alerts`` and attaches
the current snapshot. It does not divide late counts by outcome counts.
Backlog and capacity are hypotheses, not findings.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.errors import UndefinedTable
from psycopg2.extras import RealDictCursor

from backend.app.alerts import AlertsNotPublished
from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.orders import GoldNotPublished
from backend.app.schemas import _decimal_json

EVIDENCE_SOURCE = "gold.business_alerts"
REPORT_KIND = "template"

HYPOTHESES = (
    {"label": "hypothesis", "statement": "Fulfilment backlog"},
    {"label": "hypothesis", "statement": "Capacity constraint"},
)

ASSUMPTIONS = (
    "baseline_rate and observed_rate are copied from gold.business_alerts. "
    "This report does not divide late counts by outcome counts.",
    "Counts are shipping-outcome rows stored on the alert. "
    "They are not confirmed distinct shipments.",
    "Statements labeled hypothesis are not findings. The alert does not establish a cause.",
)


class AlertNotFound(Exception):
    """The alert is not stored on the current Gold snapshot."""


def _scope_phrase(scope: str) -> str:
    if scope == "overall":
        return "the overall late shipping rate"
    prefix = "shipping_mode:"
    if scope.startswith(prefix):
        return f"the {scope[len(prefix):]} late shipping rate"
    return f"the late shipping rate for {scope}"


def _scope_title(scope: str) -> str:
    if scope == "overall":
        return "overall"
    prefix = "shipping_mode:"
    if scope.startswith(prefix):
        return scope[len(prefix):]
    return scope


def build_incident_report(
    alert: dict[str, Any],
    *,
    snapshot_at: datetime,
    run_id: int,
) -> dict[str, Any]:
    """Copy one stored alert into a template report for this snapshot."""
    baseline_rate = Decimal(alert["baseline_rate"])
    observed_rate = Decimal(alert["observed_rate"])
    baseline_outcomes = int(alert["baseline_outcome_count"])
    observed_outcomes = int(alert["observed_outcome_count"])
    baseline_late = int(alert["baseline_late_count"])
    observed_late = int(alert["observed_late_count"])
    metric = str(alert["metric"])
    scope = str(alert["scope"])
    batch_id = str(alert["batch_id"])
    threshold_rule = str(alert["threshold_rule"])
    phrase = _scope_phrase(scope)
    summary = (
        f"Stored alert {int(alert['alert_id'])} for snapshot {snapshot_at.isoformat()}. "
        f"{phrase[:1].upper()}{phrase[1:]} in batch {batch_id} is {_decimal_json(observed_rate)} "
        f"({observed_late} late outcomes out of {observed_outcomes}). "
        f"Earlier outcome batches are {_decimal_json(baseline_rate)} "
        f"({baseline_late} late outcomes out of {baseline_outcomes}). "
        f"The metric is {metric}. The stored rule is {threshold_rule}. "
        "These rates are copied from the alert and are not recalculated from the counts."
    )
    return {
        "report_kind": REPORT_KIND,
        "alert_id": int(alert["alert_id"]),
        "snapshot_at": snapshot_at,
        "run_id": int(run_id),
        "detected_at": alert["detected_at"],
        "severity": str(alert["severity"]),
        "title": f"Late shipping incident: {_scope_title(scope)}",
        "summary": summary,
        "evidence": {
            "source": EVIDENCE_SOURCE,
            "metric": metric,
            "scope": scope,
            "baseline_rate": baseline_rate,
            "observed_rate": observed_rate,
            "baseline_outcome_count": baseline_outcomes,
            "observed_outcome_count": observed_outcomes,
            "baseline_late_count": baseline_late,
            "observed_late_count": observed_late,
            "batch_id": batch_id,
            "threshold_rule": threshold_rule,
            "min_sample_size": int(alert["min_sample_size"]),
        },
        "hypotheses": [dict(item) for item in HYPOTHESES],
        "assumptions": list(ASSUMPTIONS),
    }


def fetch_incident(alert_id: int) -> dict[str, Any]:
    """Load one current-snapshot alert and assemble its incident report."""
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute("SELECT run_id, snapshot_at FROM gold.current_snapshot")
                snapshot = cur.fetchone()
            except psycopg2.Error as exc:
                raise GoldNotPublished() from exc
            if snapshot is None or snapshot["snapshot_at"] is None or snapshot["run_id"] is None:
                raise GoldNotPublished()
            snapshot_at = snapshot["snapshot_at"]
            run_id = int(snapshot["run_id"])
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
                      AND alert_id = %s
                    """,
                    (snapshot_at, alert_id),
                )
                row = cur.fetchone()
            except UndefinedTable as exc:
                raise AlertsNotPublished() from exc
    finally:
        conn.close()
    if row is None:
        raise AlertNotFound()
    return build_incident_report(dict(row), snapshot_at=snapshot_at, run_id=run_id)
