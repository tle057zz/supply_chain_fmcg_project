"""Approve, reject, and assign a stored recommendation.

Writes status, decision history, and one task. Copies the stored evidence.
Does not change shipping outcomes, orders, or prices.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.errors import UndefinedTable, UniqueViolation
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.orders import GoldNotPublished
from backend.app.recommendations import RecommendationsNotPublished, _evidence, _load_json, _row

PENDING = "pending_review"
APPROVED = "approved"
REJECTED = "rejected"
ASSIGNED = "assigned"
OPEN_TASK = "open"

DECISION_TARGETS = {"approve": APPROVED, "reject": REJECTED}

RECOMMENDATION_COLUMNS = """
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
"""


class DecisionConflict(Exception):
    """The recommendation is not in the status this action requires."""


class DecisionInvalid(Exception):
    """Reviewer or rationale was blank."""


class DecisionsNotPublished(Exception):
    """The decision tables are not in the warehouse yet."""


def decision_transition(status: str, action: str) -> str:
    """Return the next status for approve or reject."""
    if status != PENDING:
        raise DecisionConflict("Only a pending recommendation can be approved or rejected.")
    try:
        return DECISION_TARGETS[action]
    except KeyError as exc:
        raise DecisionConflict("Action must be approve or reject.") from exc


def task_transition(status: str) -> str:
    """Return assigned when a task may be stored."""
    if status == APPROVED:
        return ASSIGNED
    if status == ASSIGNED:
        raise DecisionConflict("This recommendation already has a task.")
    if status == REJECTED:
        raise DecisionConflict("A rejected recommendation cannot be assigned.")
    raise DecisionConflict("Approve the recommendation before assigning a task.")


def _required_text(value: str, label: str) -> str:
    text = value.strip()
    if not text:
        raise DecisionInvalid(f"{label} must not be blank.")
    return text


def _snapshot_at(conn):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute("SELECT snapshot_at FROM gold.current_snapshot")
            row = cur.fetchone()
        except psycopg2.Error as exc:
            raise GoldNotPublished() from exc
    if row is None or row["snapshot_at"] is None:
        raise GoldNotPublished()
    return row["snapshot_at"]


def _load_recommendation(conn, recommendation_id: int, snapshot_at, *, lock: bool) -> dict[str, Any]:
    sql = f"""
        SELECT {RECOMMENDATION_COLUMNS}
        FROM gold.ai_recommendations
        WHERE recommendation_id = %s
          AND snapshot_at = %s
    """
    if lock:
        sql += " FOR UPDATE"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute(sql, (recommendation_id, snapshot_at))
            row = cur.fetchone()
        except UndefinedTable as exc:
            raise RecommendationsNotPublished() from exc
    if row is None:
        raise RecommendationNotFound()
    return _row(dict(row))


class RecommendationNotFound(Exception):
    """The recommendation is not on the current Gold snapshot."""


def _decision_row(row: dict[str, Any]) -> dict[str, Any]:
    evidence = [_evidence(item) for item in _load_json(row["evidence"])]
    return {
        "decision_id": int(row["decision_id"]),
        "recommendation_id": int(row["recommendation_id"]),
        "from_status": row["from_status"],
        "to_status": row["to_status"],
        "reviewer": row["reviewer"],
        "rationale": row["rationale"],
        "evidence": evidence,
        "decided_at": row["decided_at"],
    }


def _insert_history(
    conn,
    *,
    recommendation_id: int,
    from_status: str,
    to_status: str,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute(
                """
                INSERT INTO gold.decision_history (
                    recommendation_id, from_status, to_status,
                    reviewer, rationale, evidence, decided_at
                )
                SELECT %s, %s, %s, %s, %s, evidence, clock_timestamp()
                FROM gold.ai_recommendations
                WHERE recommendation_id = %s
                RETURNING
                    decision_id, recommendation_id, from_status, to_status,
                    reviewer, rationale, evidence::text AS evidence, decided_at
                """,
                (
                    recommendation_id,
                    from_status,
                    to_status,
                    reviewer,
                    rationale,
                    recommendation_id,
                ),
            )
            row = cur.fetchone()
        except UndefinedTable as exc:
            raise DecisionsNotPublished() from exc
    if row is None:
        raise RecommendationNotFound()
    return _decision_row(dict(row))


def _set_status(conn, recommendation_id: int, from_status: str, to_status: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE gold.ai_recommendations
            SET status = %s
            WHERE recommendation_id = %s
              AND status = %s
            """,
            (to_status, recommendation_id, from_status),
        )
        if cur.rowcount != 1:
            raise DecisionConflict("The recommendation status changed before this action was saved.")


def apply_decision(
    conn,
    recommendation_id: int,
    *,
    action: str,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    """Approve or reject one current-snapshot recommendation. Does not commit."""
    reviewer = _required_text(reviewer, "Reviewer")
    rationale = _required_text(rationale, "Rationale")
    snapshot_at = _snapshot_at(conn)
    current = _load_recommendation(conn, recommendation_id, snapshot_at, lock=True)
    to_status = decision_transition(current["status"], action)
    _set_status(conn, recommendation_id, current["status"], to_status)
    decision = _insert_history(
        conn,
        recommendation_id=recommendation_id,
        from_status=current["status"],
        to_status=to_status,
        reviewer=reviewer,
        rationale=rationale,
    )
    updated = _load_recommendation(conn, recommendation_id, snapshot_at, lock=False)
    return {"recommendation": updated, "decision": decision}


def _task_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": int(row["task_id"]),
        "recommendation_id": int(row["recommendation_id"]),
        "owner": row["owner"],
        "due_date": row["due_date"],
        "reviewer": row["reviewer"],
        "rationale": row["rationale"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def apply_task(
    conn,
    *,
    recommendation_id: int,
    owner: str,
    due_date: date,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    """Store one task for an approved recommendation. Does not commit."""
    owner = _required_text(owner, "Owner")
    reviewer = _required_text(reviewer, "Reviewer")
    rationale = _required_text(rationale, "Rationale")
    snapshot_at = _snapshot_at(conn)
    current = _load_recommendation(conn, recommendation_id, snapshot_at, lock=True)
    to_status = task_transition(current["status"])
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute(
                """
                INSERT INTO gold.action_tasks (
                    recommendation_id, owner, due_date, reviewer, rationale, status, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, clock_timestamp()
                )
                RETURNING
                    task_id, recommendation_id, owner, due_date,
                    reviewer, rationale, status, created_at
                """,
                (recommendation_id, owner, due_date, reviewer, rationale, OPEN_TASK),
            )
            task = dict(cur.fetchone())
        except UniqueViolation as exc:
            raise DecisionConflict("This recommendation already has a task.") from exc
        except UndefinedTable as exc:
            raise DecisionsNotPublished() from exc
    _set_status(conn, recommendation_id, current["status"], to_status)
    decision = _insert_history(
        conn,
        recommendation_id=recommendation_id,
        from_status=current["status"],
        to_status=to_status,
        reviewer=reviewer,
        rationale=rationale,
    )
    updated = _load_recommendation(conn, recommendation_id, snapshot_at, lock=False)
    return {"recommendation": updated, "task": _task_row(task), "decision": decision}


def _commit(work) -> dict[str, Any]:
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        payload = work(conn)
        conn.commit()
        return payload
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def record_decision(
    recommendation_id: int,
    *,
    action: str,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    return _commit(
        lambda conn: apply_decision(
            conn,
            recommendation_id,
            action=action,
            reviewer=reviewer,
            rationale=rationale,
        )
    )


def record_task(
    *,
    recommendation_id: int,
    owner: str,
    due_date: date,
    reviewer: str,
    rationale: str,
) -> dict[str, Any]:
    return _commit(
        lambda conn: apply_task(
            conn,
            recommendation_id=recommendation_id,
            owner=owner,
            due_date=due_date,
            reviewer=reviewer,
            rationale=rationale,
        )
    )


def fetch_recommendation_detail(recommendation_id: int) -> dict[str, Any]:
    """Read one current-snapshot recommendation, its history, and its task."""
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        snapshot_at = _snapshot_at(conn)
        recommendation = _load_recommendation(
            conn, recommendation_id, snapshot_at, lock=False
        )
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(
                    """
                    SELECT
                        decision_id, recommendation_id, from_status, to_status,
                        reviewer, rationale, evidence::text AS evidence, decided_at
                    FROM gold.decision_history
                    WHERE recommendation_id = %s
                    ORDER BY decision_id
                    """,
                    (recommendation_id,),
                )
                decisions = [_decision_row(dict(row)) for row in cur.fetchall()]
                cur.execute(
                    """
                    SELECT
                        task_id, recommendation_id, owner, due_date,
                        reviewer, rationale, status, created_at
                    FROM gold.action_tasks
                    WHERE recommendation_id = %s
                    """,
                    (recommendation_id,),
                )
                task_row = cur.fetchone()
            except UndefinedTable as exc:
                raise DecisionsNotPublished() from exc
    finally:
        conn.close()
    task = _task_row(dict(task_row)) if task_row is not None else None
    return {"recommendation": recommendation, "decisions": decisions, "task": task}


def _fact_counts(conn) -> dict[str, int]:
    counts = {}
    with conn.cursor() as cur:
        for table in (
            "gold.fact_shipping_outcomes",
            "gold.fact_orders",
            "gold.fact_order_items",
        ):
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = int(cur.fetchone()[0])
    return counts


def _history_count(conn, recommendation_id: int) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)
            FROM gold.decision_history
            WHERE recommendation_id = %s
            """,
            (recommendation_id,),
        )
        return int(cur.fetchone()[0])


def _proof_alert(conn, snapshot_at, scope: str, batch_id: str) -> None:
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
            """,
            (snapshot_at, scope, batch_id),
        )


def prove_decisions(conn) -> list[str]:
    """Approve, reject, and assign rolled-back proof rows. Does not commit."""
    from datetime import date as date_cls

    gold_dir = Path(__file__).resolve().parents[2] / "pipelines" / "gold"
    if str(gold_dir) not in sys.path:
        sys.path.insert(0, str(gold_dir))
    import publish_recommendations as publisher

    errors: list[str] = []
    approve_scope = "proof:decision-approve"
    reject_scope = "proof:decision-reject"
    facts_before = _fact_counts(conn)
    snapshot = publisher._snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)
            FROM gold.business_alerts
            WHERE snapshot_at = %s AND scope IN (%s, %s)
            """,
            (snapshot_at, approve_scope, reject_scope),
        )
        if int(cur.fetchone()[0]):
            errors.append("Decision proof: proof alerts are already stored.")
            return errors
    try:
        _proof_alert(conn, snapshot_at, approve_scope, "zzz_decision_proof_approve")
        _proof_alert(conn, snapshot_at, reject_scope, "zzz_decision_proof_reject")
        publisher.publish_recommendations(conn)
        stored = {
            row["scope"]: row
            for row in publisher.stored_recommendations(conn, snapshot_at)
            if row["scope"] in {approve_scope, reject_scope}
        }
        if set(stored) != {approve_scope, reject_scope}:
            errors.append("Decision proof: expected two proof recommendations.")
            return errors
        approved_id = int(stored[approve_scope]["recommendation_id"])
        rejected_id = int(stored[reject_scope]["recommendation_id"])
        approved = apply_decision(
            conn,
            approved_id,
            action="approve",
            reviewer="demo-reviewer",
            rationale="The stored rate gap is large enough to review.",
        )
        if approved["recommendation"]["status"] != APPROVED:
            errors.append("Decision proof: approve did not set status to approved.")
        decision = approved["decision"]
        if decision["from_status"] != PENDING or decision["to_status"] != APPROVED:
            errors.append("Decision proof: approve history statuses were wrong.")
        if decision["reviewer"] != "demo-reviewer":
            errors.append("Decision proof: reviewer was not stored.")
        evidence = decision["evidence"][0]
        if Decimal(evidence["observed_rate"]) != Decimal("0.70000000"):
            errors.append("Decision proof: history recomputed the observed rate.")
        if Decimal(evidence["baseline_rate"]) != Decimal("0.40000000"):
            errors.append("Decision proof: history recomputed the baseline rate.")
        if "0.25" in approved["recommendation"]["summary"]:
            errors.append("Decision proof: summary recomputed the late rate.")
        history_before = _history_count(conn, approved_id)
        publisher.publish_recommendations(conn)
        again = _load_recommendation(conn, approved_id, snapshot_at, lock=False)
        if again["status"] != APPROVED:
            errors.append("Decision proof: publishing again cleared the approval.")
        if _history_count(conn, approved_id) != history_before:
            errors.append("Decision proof: publishing again added a decision row.")
        try:
            apply_decision(
                conn,
                approved_id,
                action="reject",
                reviewer="demo-reviewer",
                rationale="Second decision.",
            )
        except DecisionConflict:
            pass
        else:
            errors.append("Decision proof: a second decision was accepted.")
        assigned = apply_task(
            conn,
            recommendation_id=approved_id,
            owner="demo-owner",
            due_date=date_cls(2026, 4, 1),
            reviewer="demo-reviewer",
            rationale="Ask the owner to review the affected batch.",
        )
        if assigned["recommendation"]["status"] != ASSIGNED:
            errors.append("Decision proof: assign did not set status to assigned.")
        if assigned["task"]["status"] != OPEN_TASK or assigned["task"]["owner"] != "demo-owner":
            errors.append("Decision proof: the task was not stored.")
        if assigned["decision"]["from_status"] != APPROVED or assigned["decision"]["to_status"] != ASSIGNED:
            errors.append("Decision proof: assign history statuses were wrong.")
        try:
            apply_task(
                conn,
                recommendation_id=approved_id,
                owner="demo-owner",
                due_date=date_cls(2026, 4, 2),
                reviewer="demo-reviewer",
                rationale="Assign again.",
            )
        except DecisionConflict:
            pass
        else:
            errors.append("Decision proof: a second task was accepted.")
        rejected = apply_decision(
            conn,
            rejected_id,
            action="reject",
            reviewer="demo-reviewer",
            rationale="The review will not continue.",
        )
        if rejected["recommendation"]["status"] != REJECTED:
            errors.append("Decision proof: reject did not set status to rejected.")
        publisher.publish_recommendations(conn)
        rejected_again = _load_recommendation(conn, rejected_id, snapshot_at, lock=False)
        if rejected_again["status"] != REJECTED:
            errors.append("Decision proof: publishing again cleared the rejection.")
        try:
            apply_task(
                conn,
                recommendation_id=rejected_id,
                owner="demo-owner",
                due_date=date_cls(2026, 4, 1),
                reviewer="demo-reviewer",
                rationale="Should not assign.",
            )
        except DecisionConflict:
            pass
        else:
            errors.append("Decision proof: a rejected recommendation accepted a task.")
        if _fact_counts(conn) != facts_before:
            errors.append("Decision proof: fact counts changed.")
    except psycopg2.Error as exc:
        errors.append(f"Decision proof failed: {exc.pgerror or exc}")
    return errors


def apply_decision_ddl(conn) -> None:
    gold_dir = Path(__file__).resolve().parents[2] / "pipelines" / "gold"
    with conn.cursor() as cur:
        cur.execute((gold_dir / "006_gold_recommendations.sql").read_text(encoding="utf-8"))
        cur.execute((gold_dir / "007_gold_decisions.sql").read_text(encoding="utf-8"))
    conn.commit()


def _proof_rows_left(conn) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                (SELECT count(*) FROM gold.business_alerts WHERE scope LIKE 'proof:decision-%')
                + (SELECT count(*) FROM gold.ai_recommendations WHERE scope LIKE 'proof:decision-%')
                + (
                    SELECT count(*)
                    FROM gold.decision_history h
                    JOIN gold.ai_recommendations r
                      ON r.recommendation_id = h.recommendation_id
                    WHERE r.scope LIKE 'proof:decision-%'
                )
                + (
                    SELECT count(*)
                    FROM gold.action_tasks t
                    JOIN gold.ai_recommendations r
                      ON r.recommendation_id = t.recommendation_id
                    WHERE r.scope LIKE 'proof:decision-%'
                )
            """
        )
        return int(cur.fetchone()[0])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Prove approve, reject, and assign on rolled-back rows, and that facts stay unchanged",
    )
    args = parser.parse_args(argv)
    if not args.check:
        parser.error("Pass --check. Decisions are recorded through the API.")

    from backend.app.db import redacted_host

    dsn = load_dsn()
    print(f"Connecting to {redacted_host(dsn)}")
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc
    try:
        conn.autocommit = False
        apply_decision_ddl(conn)
        facts_before = _fact_counts(conn)
        try:
            errors = prove_decisions(conn)
        finally:
            conn.rollback()
        if _fact_counts(conn) != facts_before:
            errors.append("Decision proof: rolling back changed fact counts.")
        if _proof_rows_left(conn):
            errors.append("Decision proof: proof rows remained after rollback.")
        if errors:
            print("decision check failed:")
            for message in errors:
                print(f"  {message}")
            return 1
        print("decision check ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
