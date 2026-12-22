#!/usr/bin/env python3
"""Day 9.2 — Save one pending recommendation per stored alert.

Reads gold.business_alerts and gold.current_snapshot. Rates are copied from
the alert through the incident report. The same alert does not insert a
second row, and a second publish does not change the stored row. A later
snapshot keeps the recommendation.

This script does not update shipping outcomes, orders, or prices.

Examples:
  python3 pipelines/gold/publish_recommendations.py
  python3 pipelines/gold/publish_recommendations.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.recommendations import build_recommendation
from backend.app.schemas import _decimal_json

GOLD_DIR = Path(__file__).resolve().parent
DDL_ALERTS = GOLD_DIR / "005_gold_business_alerts.sql"
DDL_RECOMMENDATIONS = GOLD_DIR / "006_gold_recommendations.sql"
DDL_DECISIONS = GOLD_DIR / "007_gold_decisions.sql"

PROOF_SCOPE = "proof:recommendation"
PROOF_BATCH_ID = "zzz_recommendation_proof"
FACT_TABLES = (
    "gold.fact_shipping_outcomes",
    "gold.fact_orders",
    "gold.fact_order_items",
)

INSERT_SQL = """
INSERT INTO gold.ai_recommendations (
    alert_id, snapshot_at, run_id, scope, metric,
    title, severity, summary,
    evidence, hypotheses, recommended_actions, assumptions,
    status, requires_human_approval, created_at
) VALUES (
    %s, %s, %s, %s, %s,
    %s, %s, %s,
    %s, %s, %s, %s,
    %s, %s, clock_timestamp()
)
ON CONFLICT DO NOTHING
"""


class SnapshotNotPublished(Exception):
    """gold.current_snapshot has no row."""


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_ALERTS.read_text(encoding="utf-8"))
        cur.execute(DDL_RECOMMENDATIONS.read_text(encoding="utf-8"))
        cur.execute(DDL_DECISIONS.read_text(encoding="utf-8"))
    conn.commit()


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _decimal_json(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return value


def _snapshot(conn) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute("SELECT run_id, snapshot_at FROM gold.current_snapshot")
            row = cur.fetchone()
        except psycopg2.Error as exc:
            raise SnapshotNotPublished(
                "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
            ) from exc
    if row is None or row["snapshot_at"] is None or row["run_id"] is None:
        raise SnapshotNotPublished(
            "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
        )
    return {"run_id": int(row["run_id"]), "snapshot_at": row["snapshot_at"]}


def _load_json(value: Any) -> Any:
    if isinstance(value, str):
        return json.loads(value)
    return value


def stored_alerts(conn, snapshot_at=None) -> list[dict[str, Any]]:
    sql = """
            SELECT
                alert_id, detected_at, metric, scope, batch_id,
                baseline_rate, observed_rate,
                baseline_outcome_count, observed_outcome_count,
                baseline_late_count, observed_late_count,
                severity, threshold_rule, min_sample_size, snapshot_at
            FROM gold.business_alerts
    """
    params: tuple[Any, ...] = ()
    if snapshot_at is not None:
        sql += " WHERE snapshot_at = %s"
        params = (snapshot_at,)
    sql += " ORDER BY scope, alert_id"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def stored_recommendations(conn, snapshot_at=None) -> list[dict[str, Any]]:
    sql = """
            SELECT
                recommendation_id, alert_id, snapshot_at, run_id, scope, metric,
                title, severity, summary,
                evidence::text AS evidence,
                hypotheses::text AS hypotheses,
                recommended_actions::text AS recommended_actions,
                assumptions::text AS assumptions,
                status, requires_human_approval, created_at
            FROM gold.ai_recommendations
    """
    params: tuple[Any, ...] = ()
    if snapshot_at is not None:
        sql += " WHERE snapshot_at = %s"
        params = (snapshot_at,)
    sql += " ORDER BY scope, recommendation_id"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        rows = []
        for row in cur.fetchall():
            item = dict(row)
            item["evidence"] = _load_json(item["evidence"])
            item["hypotheses"] = _load_json(item["hypotheses"])
            item["recommended_actions"] = _load_json(item["recommended_actions"])
            item["assumptions"] = _load_json(item["assumptions"])
            rows.append(item)
        return rows


def _signature(rows: list[dict[str, Any]]) -> list[tuple]:
    signature = []
    for row in rows:
        signature.append(
            (
                int(row["recommendation_id"]),
                int(row["alert_id"]),
                row["scope"],
                row["status"],
                bool(row["requires_human_approval"]),
                row["summary"],
                json.dumps(row["evidence"], sort_keys=True),
                json.dumps(row["hypotheses"], sort_keys=True),
                json.dumps(row["recommended_actions"], sort_keys=True),
                json.dumps(row["assumptions"], sort_keys=True),
                row["created_at"],
            )
        )
    return signature


def _fact_counts(conn) -> dict[str, int]:
    counts = {}
    with conn.cursor() as cur:
        for table in FACT_TABLES:
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = int(cur.fetchone()[0])
    return counts


def publish_recommendations(conn) -> dict[str, Any]:
    """Insert missing recommendations for stored alerts. Does not commit."""
    snapshot = _snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    run_id = snapshot["run_id"]
    alerts = stored_alerts(conn)
    inserted = 0
    with conn.cursor() as cur:
        for alert in alerts:
            row = build_recommendation(
                alert,
                snapshot_at=alert["snapshot_at"],
                run_id=run_id,
            )
            cur.execute(
                INSERT_SQL,
                (
                    row["alert_id"],
                    row["snapshot_at"],
                    row["run_id"],
                    row["scope"],
                    row["metric"],
                    row["title"],
                    row["severity"],
                    row["summary"],
                    Json(_jsonable(row["evidence"])),
                    Json(_jsonable(row["hypotheses"])),
                    Json(row["recommended_actions"]),
                    Json(row["assumptions"]),
                    row["status"],
                    row["requires_human_approval"],
                ),
            )
            inserted += cur.rowcount
    rows = stored_recommendations(conn)
    return {
        "snapshot_at": snapshot_at,
        "run_id": run_id,
        "inserted": inserted,
        "recommendations": len(rows),
        "scopes": [row["scope"] for row in rows],
    }


def prove_duplicate_skipped(conn) -> list[str]:
    """Insert one proof alert, require one recommendation, then roll it back."""
    errors: list[str] = []
    snapshot = _snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    before_facts = _fact_counts(conn)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)
            FROM gold.business_alerts
            WHERE snapshot_at = %s AND scope = %s
            """,
            (snapshot_at, PROOF_SCOPE),
        )
        if int(cur.fetchone()[0]):
            errors.append("Recommendation proof: proof alert is already stored.")
            return errors
        cur.execute("SAVEPOINT recommendation_proof")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO gold.business_alerts (
                    snapshot_at, detected_at, metric, scope,
                    baseline_rate, observed_rate,
                    baseline_outcome_count, observed_outcome_count,
                    baseline_late_count, observed_late_count,
                    severity, batch_id, threshold_rule, min_sample_size
                ) VALUES (
                    %s, clock_timestamp(), 'late_shipping_rate', %s,
                    0.40000000, 0.70000000,
                    1000, 200,
                    100, 50,
                    'high', %s, 'observed_minus_baseline_gt_0_15', 100
                )
                RETURNING alert_id
                """,
                (snapshot_at, PROOF_SCOPE, PROOF_BATCH_ID),
            )
            alert_id = int(cur.fetchone()[0])
        first = publish_recommendations(conn)
        stored = [
            row
            for row in stored_recommendations(conn)
            if row["scope"] == PROOF_SCOPE
        ]
        if len(stored) != 1:
            errors.append(
                f"Recommendation proof: expected one row, found {len(stored)}."
            )
            return errors
        proof = stored[0]
        if int(proof["alert_id"]) != alert_id:
            errors.append("Recommendation proof: alert_id did not match the proof alert.")
        if proof["status"] != "pending_review" or proof["requires_human_approval"] is not True:
            errors.append("Recommendation proof: the row was not pending human review.")
        evidence = proof["evidence"][0]
        if Decimal(evidence["baseline_rate"]) != Decimal("0.40000000"):
            errors.append(
                f"Recommendation proof: baseline rate was {evidence['baseline_rate']}."
            )
        if Decimal(evidence["observed_rate"]) != Decimal("0.70000000"):
            errors.append(
                f"Recommendation proof: observed rate was {evidence['observed_rate']}."
            )
        if "0.25" in proof["summary"] or "0.1" in proof["summary"]:
            errors.append("Recommendation proof: summary recomputed the late rate.")
        if _fact_counts(conn) != before_facts:
            errors.append("Recommendation proof: fact counts changed.")
        if first["inserted"] < 1:
            errors.append("Recommendation proof: the first publish did not insert.")
        again = publish_recommendations(conn)
        if again["inserted"] != 0:
            errors.append("Recommendation proof: the second publish inserted another row.")
        again_rows = [
            row
            for row in stored_recommendations(conn)
            if row["scope"] == PROOF_SCOPE
        ]
        if len(again_rows) != 1 or int(again_rows[0]["recommendation_id"]) != int(
            proof["recommendation_id"]
        ):
            errors.append("Recommendation proof: the second publish changed the stored row.")
        if again_rows and again_rows[0]["created_at"] != proof["created_at"]:
            errors.append("Recommendation proof: the second publish changed created_at.")
    except psycopg2.Error as exc:
        errors.append(f"Recommendation proof failed: {exc.pgerror or exc}")
    finally:
        with conn.cursor() as cur:
            cur.execute("ROLLBACK TO SAVEPOINT recommendation_proof")
            cur.execute("RELEASE SAVEPOINT recommendation_proof")
    if _fact_counts(conn) != before_facts:
        errors.append("Recommendation proof: rolling back changed fact counts.")
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                (SELECT count(*) FROM gold.business_alerts
                 WHERE snapshot_at = %s AND scope = %s),
                (SELECT count(*) FROM gold.ai_recommendations
                 WHERE snapshot_at = %s AND scope = %s)
            """,
            (snapshot_at, PROOF_SCOPE, snapshot_at, PROOF_SCOPE),
        )
        alerts_left, recommendations_left = cur.fetchone()
    if int(alerts_left) or int(recommendations_left):
        errors.append("Recommendation proof: proof rows remained after rollback.")
    return errors


def prove_recommendation_persists(conn) -> list[str]:
    """A recommendation for an older snapshot stays in the stored queue."""
    errors: list[str] = []
    snapshot = _snapshot(conn)
    with conn.cursor() as cur:
        cur.execute("SAVEPOINT recommendation_persist")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO gold.business_alerts (
                    snapshot_at, detected_at, metric, scope,
                    baseline_rate, observed_rate,
                    baseline_outcome_count, observed_outcome_count,
                    baseline_late_count, observed_late_count,
                    severity, batch_id, threshold_rule, min_sample_size
                ) VALUES (
                    %s - interval '1 day', clock_timestamp(), 'late_shipping_rate', %s,
                    0.40000000, 0.70000000,
                    1000, 200,
                    100, 50,
                    'high', %s, 'observed_minus_baseline_gt_0_15', 100
                )
                """,
                (snapshot["snapshot_at"], "proof:persist-recommendation", "zzz_persist_recommendation"),
            )
        first = publish_recommendations(conn)
        stored = [
            row
            for row in stored_recommendations(conn)
            if row["scope"] == "proof:persist-recommendation"
        ]
        if len(stored) != 1:
            errors.append(
                "Recommendation persist: expected one row, found "
                f"{len(stored)}."
            )
        elif stored[0]["snapshot_at"] == snapshot["snapshot_at"]:
            errors.append(
                "Recommendation persist: the row was stored on the current snapshot."
            )
        if first["inserted"] < 1 and not stored:
            errors.append("Recommendation persist: the publish did not insert.")
        again = publish_recommendations(conn)
        if again["inserted"] != 0:
            errors.append("Recommendation persist: a second publish inserted another row.")
    except psycopg2.Error as exc:
        errors.append(f"Recommendation persist failed: {exc.pgerror or exc}")
    finally:
        with conn.cursor() as cur:
            cur.execute("ROLLBACK TO SAVEPOINT recommendation_persist")
            cur.execute("RELEASE SAVEPOINT recommendation_persist")
    leftover = [
        row
        for row in stored_recommendations(conn)
        if row["scope"] == "proof:persist-recommendation"
    ]
    if leftover:
        errors.append("Recommendation persist: proof rows remained after rollback.")
    return errors


def format_summary(summary: dict[str, Any]) -> str:
    scopes = ",".join(summary["scopes"]) or "none"
    return (
        f"snapshot_at={summary['snapshot_at'].isoformat()}  "
        f"inserted={summary['inserted']}  "
        f"recommendations={summary['recommendations']}  "
        f"scopes={scopes}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Prove a rolled-back alert saves one recommendation and a second publish leaves it unchanged",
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
            summary = publish_recommendations(conn)
        except SnapshotNotPublished as exc:
            conn.rollback()
            raise SystemExit(str(exc)) from exc
        print(f"action=published  {format_summary(summary)}")
        if not args.check:
            conn.commit()
            return 0

        errors = prove_duplicate_skipped(conn)
        errors.extend(prove_recommendation_persists(conn))
        if errors:
            conn.rollback()
            print("recommendation check failed:")
            for message in errors:
                print(f"  {message}")
            return 1
        signature = _signature(stored_recommendations(conn))
        conn.commit()
        again = publish_recommendations(conn)
        if _signature(stored_recommendations(conn)) != signature:
            conn.rollback()
            print("recommendation check failed:")
            print("  Publishing the same snapshot a second time changed the recommendations.")
            return 1
        if again["inserted"] != 0:
            conn.rollback()
            print("recommendation check failed:")
            print("  Publishing the same snapshot a second time inserted another recommendation.")
            return 1
        conn.commit()
        print("recommendation check ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
