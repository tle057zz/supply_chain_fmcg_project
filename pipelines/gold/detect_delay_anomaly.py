#!/usr/bin/env python3
"""Day 8.2 — Alert when the latest outcome batch jumps above earlier ones.

Reads published gold.fact_shipping_outcomes only. The latest source_batch_id
is compared with every earlier outcome batch in the snapshot. Scopes are the
overall late rate and Standard Class. Both the latest batch and the baseline
need at least 100 outcomes in that scope.

An alert is stored when the latest rate exceeds the baseline by more than
15 percentage points. That gap is above the clean replay's largest jump
(12.0 points on Standard Class, 9.8 points overall) and below the delay-spike
batch (15.5 points overall, 20.9 points on Standard Class versus earlier
outcome batches). The detector does not read ground-truth manifests.

The same metric, scope, and batch inserts once. A later snapshot keeps that row.
Later rows stay in Gold.

Examples:
  python3 pipelines/gold/detect_delay_anomaly.py
  python3 pipelines/gold/detect_delay_anomaly.py --check
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

GOLD_DIR = Path(__file__).resolve().parent
DDL_ALERTS = GOLD_DIR / "005_gold_business_alerts.sql"

MIN_SAMPLE_SIZE = 100
DELTA_THRESHOLD = Decimal("0.15")
RATE_SCALE = Decimal("0.00000001")
METRIC = "late_shipping_rate"
THRESHOLD_RULE = "observed_minus_baseline_gt_0_15"
SEVERITY = "high"
OVERALL_SCOPE = "overall"
STANDARD_SCOPE = "shipping_mode:Standard Class"
PROOF_BATCH_ID = "zzz_delay_spike_proof"
PROOF_ROWS = 200
PERSIST_SCOPE = "proof:persist"
PERSIST_BATCH_ID = "zzz_persist_proof"

BATCH_SQL = """
SELECT
    source_batch_id,
    count(*)::bigint AS outcome_count,
    count(*) FILTER (WHERE late_delivery_risk IS TRUE)::bigint AS late_count,
    count(*) FILTER (WHERE shipping_mode = 'Standard Class')::bigint AS standard_count,
    count(*) FILTER (
        WHERE shipping_mode = 'Standard Class' AND late_delivery_risk IS TRUE
    )::bigint AS standard_late_count
FROM gold.fact_shipping_outcomes
GROUP BY source_batch_id
"""

CANDIDATE_SQL = """
WITH batches AS (
    SELECT
        source_batch_id,
        count(*)::bigint AS outcome_count,
        count(*) FILTER (WHERE late_delivery_risk IS TRUE)::bigint AS late_count,
        count(*) FILTER (WHERE shipping_mode = 'Standard Class')::bigint AS standard_count,
        count(*) FILTER (
            WHERE shipping_mode = 'Standard Class' AND late_delivery_risk IS TRUE
        )::bigint AS standard_late_count
    FROM gold.fact_shipping_outcomes
    GROUP BY source_batch_id
),
latest AS (
    SELECT *
    FROM batches
    ORDER BY source_batch_id DESC
    LIMIT 1
),
baseline AS (
    SELECT
        coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
        coalesce(sum(late_count), 0)::bigint AS late_count,
        coalesce(sum(standard_count), 0)::bigint AS standard_count,
        coalesce(sum(standard_late_count), 0)::bigint AS standard_late_count
    FROM batches
    WHERE source_batch_id < (SELECT source_batch_id FROM latest)
),
scopes AS (
    SELECT
        %(overall)s::text AS scope,
        b.outcome_count AS baseline_outcome_count,
        b.late_count AS baseline_late_count,
        l.outcome_count AS observed_outcome_count,
        l.late_count AS observed_late_count,
        l.source_batch_id AS batch_id
    FROM latest l
    CROSS JOIN baseline b
    UNION ALL
    SELECT
        %(standard)s::text,
        b.standard_count,
        b.standard_late_count,
        l.standard_count,
        l.standard_late_count,
        l.source_batch_id
    FROM latest l
    CROSS JOIN baseline b
)
SELECT
    scope,
    batch_id,
    baseline_outcome_count,
    baseline_late_count,
    observed_outcome_count,
    observed_late_count,
    (baseline_late_count::numeric / baseline_outcome_count::numeric)::numeric(12, 8)
        AS baseline_rate,
    (observed_late_count::numeric / observed_outcome_count::numeric)::numeric(12, 8)
        AS observed_rate
FROM scopes
WHERE baseline_outcome_count >= %(min_sample)s
  AND observed_outcome_count >= %(min_sample)s
  AND (observed_late_count::numeric / observed_outcome_count::numeric)::numeric(12, 8)
      - (baseline_late_count::numeric / baseline_outcome_count::numeric)::numeric(12, 8)
      > %(min_delta)s
ORDER BY scope
"""


class SnapshotNotPublished(Exception):
    """gold.current_snapshot has no row."""


def rate_exceeds(
    observed: Decimal,
    baseline: Decimal,
    observed_n: int,
    baseline_n: int,
) -> bool:
    """True when both samples are large enough and the rate gap clears the rule."""
    if observed_n < MIN_SAMPLE_SIZE or baseline_n < MIN_SAMPLE_SIZE:
        return False
    return observed - baseline > DELTA_THRESHOLD


def _rate(late: int, outcomes: int) -> Decimal:
    return (Decimal(late) / Decimal(outcomes)).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)


def _scope_counts(row: dict[str, Any], scope: str) -> tuple[int, int]:
    if scope == OVERALL_SCOPE:
        return int(row["outcome_count"]), int(row["late_count"])
    if scope == STANDARD_SCOPE:
        return int(row["standard_count"]), int(row["standard_late_count"])
    raise ValueError(f"Unknown scope {scope}")


def python_candidates(batches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same rule as CANDIDATE_SQL, from grouped batch counts."""
    if not batches:
        return []
    latest = max(batches, key=lambda row: row["source_batch_id"])
    earlier = [
        row for row in batches if row["source_batch_id"] < latest["source_batch_id"]
    ]
    baseline = {
        "outcome_count": sum(int(row["outcome_count"]) for row in earlier),
        "late_count": sum(int(row["late_count"]) for row in earlier),
        "standard_count": sum(int(row["standard_count"]) for row in earlier),
        "standard_late_count": sum(int(row["standard_late_count"]) for row in earlier),
    }
    found: list[dict[str, Any]] = []
    for scope in (OVERALL_SCOPE, STANDARD_SCOPE):
        baseline_n, baseline_late = _scope_counts(baseline, scope)
        observed_n, observed_late = _scope_counts(latest, scope)
        if baseline_n < MIN_SAMPLE_SIZE or observed_n < MIN_SAMPLE_SIZE:
            continue
        baseline_rate = _rate(baseline_late, baseline_n)
        observed_rate = _rate(observed_late, observed_n)
        if not rate_exceeds(observed_rate, baseline_rate, observed_n, baseline_n):
            continue
        found.append(
            {
                "scope": scope,
                "batch_id": latest["source_batch_id"],
                "baseline_outcome_count": baseline_n,
                "baseline_late_count": baseline_late,
                "observed_outcome_count": observed_n,
                "observed_late_count": observed_late,
                "baseline_rate": baseline_rate,
                "observed_rate": observed_rate,
            }
        )
    return found


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_ALERTS.read_text(encoding="utf-8"))
    conn.commit()


def _snapshot_at(conn):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute("SELECT snapshot_at FROM gold.current_snapshot")
            row = cur.fetchone()
        except psycopg2.Error as exc:
            raise SnapshotNotPublished(
                "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
            ) from exc
    if row is None or row["snapshot_at"] is None:
        raise SnapshotNotPublished(
            "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
        )
    return row["snapshot_at"]


def _candidate_params() -> dict[str, Any]:
    return {
        "overall": OVERALL_SCOPE,
        "standard": STANDARD_SCOPE,
        "min_sample": MIN_SAMPLE_SIZE,
        "min_delta": DELTA_THRESHOLD,
    }


def _as_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "scope": row["scope"],
        "batch_id": row["batch_id"],
        "baseline_outcome_count": int(row["baseline_outcome_count"]),
        "baseline_late_count": int(row["baseline_late_count"]),
        "observed_outcome_count": int(row["observed_outcome_count"]),
        "observed_late_count": int(row["observed_late_count"]),
        "baseline_rate": Decimal(row["baseline_rate"]),
        "observed_rate": Decimal(row["observed_rate"]),
    }


def sql_candidates(conn) -> list[dict[str, Any]]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(CANDIDATE_SQL, _candidate_params())
        rows = cur.fetchall()
    return [_as_candidate(row) for row in rows]


def grouped_batches(conn) -> list[dict[str, Any]]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(BATCH_SQL)
        return [dict(row) for row in cur.fetchall()]


def publish_alerts(conn) -> dict[str, Any]:
    """Insert new alerts for the latest outcome batch. Does not commit."""
    snapshot_at = _snapshot_at(conn)
    inserted = 0
    with conn.cursor() as cur:
        for row in sql_candidates(conn):
            cur.execute(
                """
                INSERT INTO gold.business_alerts (
                    snapshot_at, detected_at, metric, scope,
                    baseline_rate, observed_rate,
                    baseline_outcome_count, observed_outcome_count,
                    baseline_late_count, observed_late_count,
                    severity, batch_id, threshold_rule, min_sample_size
                ) VALUES (
                    %s, clock_timestamp(), %s, %s,
                    %s, %s,
                    %s, %s,
                    %s, %s,
                    %s, %s, %s, %s
                )
                ON CONFLICT (metric, scope, batch_id) DO NOTHING
                """,
                (
                    snapshot_at,
                    METRIC,
                    row["scope"],
                    row["baseline_rate"],
                    row["observed_rate"],
                    row["baseline_outcome_count"],
                    row["observed_outcome_count"],
                    row["baseline_late_count"],
                    row["observed_late_count"],
                    SEVERITY,
                    row["batch_id"],
                    THRESHOLD_RULE,
                    MIN_SAMPLE_SIZE,
                ),
            )
            inserted += cur.rowcount
    rows = stored_alerts(conn)
    return {
        "snapshot_at": snapshot_at,
        "inserted": inserted,
        "alerts": len(rows),
        "scopes": [row["scope"] for row in rows],
    }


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


def _signature(rows: list[dict[str, Any]]) -> list[tuple]:
    signature = []
    for row in rows:
        signature.append(
            (
                int(row["alert_id"]),
                row["detected_at"],
                row["metric"],
                row["scope"],
                row["batch_id"],
                Decimal(row["baseline_rate"]),
                Decimal(row["observed_rate"]),
                int(row["baseline_outcome_count"]),
                int(row["observed_outcome_count"]),
                int(row["baseline_late_count"]),
                int(row["observed_late_count"]),
                row["severity"],
                row["threshold_rule"],
                int(row["min_sample_size"]),
            )
        )
    return signature


def verify_candidates(conn) -> list[str]:
    """Compare the SQL rule with an independent count of the same facts."""
    expected = python_candidates(grouped_batches(conn))
    actual = sql_candidates(conn)
    errors = []
    if actual != expected:
        errors.append(
            f"SQL candidates {actual} did not match the independent count {expected}."
        )
    return errors


def prove_spike(conn) -> list[str]:
    """Insert an all-late batch, require both alerts, then remove it."""
    errors: list[str] = []
    before = sql_candidates(conn)
    with conn.cursor() as cur:
        cur.execute("SAVEPOINT spike_proof")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT count(*)
                FROM gold.fact_shipping_outcomes
                WHERE order_item_id BETWEEN %s AND %s
                """,
                (-PROOF_ROWS, -1),
            )
            if int(cur.fetchone()[0]):
                errors.append("Spike proof: negative order item ids are already in Gold.")
                return errors
            cur.execute(
                """
                INSERT INTO gold.fact_shipping_outcomes (
                    order_item_id, order_id, shipping_mode,
                    late_delivery_risk, source_batch_id
                )
                SELECT
                    -i,
                    0,
                    'Standard Class',
                    TRUE,
                    %s
                FROM generate_series(1, %s) AS i
                """,
                (PROOF_BATCH_ID, PROOF_ROWS),
            )
        expected = python_candidates(grouped_batches(conn))
        actual = sql_candidates(conn)
        if actual != expected:
            errors.append(
                "Spike proof: SQL candidates did not match the independent count."
            )
        scopes = {row["scope"] for row in actual}
        if scopes != {OVERALL_SCOPE, STANDARD_SCOPE}:
            errors.append(
                f"Spike proof: expected overall and Standard Class alerts, found {sorted(scopes)}."
            )
        for row in actual:
            if row["batch_id"] != PROOF_BATCH_ID:
                errors.append(f"Spike proof: batch_id was {row['batch_id']}.")
            if row["observed_rate"] != Decimal("1.00000000"):
                errors.append(
                    f"Spike proof: {row['scope']} observed rate was {row['observed_rate']}."
                )
            if row["observed_outcome_count"] != PROOF_ROWS:
                errors.append(
                    f"Spike proof: {row['scope']} sample was {row['observed_outcome_count']}."
                )
        existing = {
            (row["scope"], row["batch_id"]) for row in stored_alerts(conn)
        }
        publish_alerts(conn)
        stored = [
            row
            for row in stored_alerts(conn)
            if row["batch_id"] == PROOF_BATCH_ID
        ]
        inserted_scopes = {row["scope"] for row in stored}
        expected_inserts = {
            row["scope"]
            for row in actual
            if (row["scope"], row["batch_id"]) not in existing
        }
        if inserted_scopes != expected_inserts:
            errors.append(
                "Spike proof: stored alerts "
                f"{sorted(inserted_scopes)} did not match {sorted(expected_inserts)}."
            )
    except psycopg2.Error as exc:
        errors.append(f"Spike proof failed: {exc.pgerror or exc}")
    finally:
        with conn.cursor() as cur:
            cur.execute("ROLLBACK TO SAVEPOINT spike_proof")
            cur.execute("RELEASE SAVEPOINT spike_proof")
    after = sql_candidates(conn)
    if after != before:
        errors.append("Spike proof: rolling back the proof batch changed live candidates.")
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)
            FROM gold.fact_shipping_outcomes
            WHERE source_batch_id = %s
            """,
            (PROOF_BATCH_ID,),
        )
        leftover = int(cur.fetchone()[0])
    if leftover:
        errors.append(f"Spike proof: {leftover} proof rows remained in Gold.")
    return errors


def prove_alert_persists(conn) -> list[str]:
    """Keep an alert visible after its detection snapshot is no longer current."""
    errors: list[str] = []
    snapshot_at = _snapshot_at(conn)
    with conn.cursor() as cur:
        cur.execute("SAVEPOINT persist_proof")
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
                    %s - interval '1 day', clock_timestamp(), %s, %s,
                    0.40000000, 0.70000000,
                    1000, 200,
                    100, 50,
                    'high', %s, %s, %s
                )
                """,
                (
                    snapshot_at,
                    METRIC,
                    PERSIST_SCOPE,
                    PERSIST_BATCH_ID,
                    THRESHOLD_RULE,
                    MIN_SAMPLE_SIZE,
                ),
            )
        visible = [
            row
            for row in stored_alerts(conn)
            if row["batch_id"] == PERSIST_BATCH_ID
        ]
        if len(visible) != 1:
            errors.append(
                f"Persist proof: expected one stored alert, found {len(visible)}."
            )
        current_only = [
            row
            for row in stored_alerts(conn, snapshot_at)
            if row["batch_id"] == PERSIST_BATCH_ID
        ]
        if current_only:
            errors.append("Persist proof: the older alert was stored on the current snapshot.")
        publish_alerts(conn)
        again = [
            row
            for row in stored_alerts(conn)
            if row["batch_id"] == PERSIST_BATCH_ID
        ]
        if len(again) != 1:
            errors.append("Persist proof: publishing again changed the stored alert.")
    except psycopg2.Error as exc:
        errors.append(f"Persist proof failed: {exc.pgerror or exc}")
    finally:
        with conn.cursor() as cur:
            cur.execute("ROLLBACK TO SAVEPOINT persist_proof")
            cur.execute("RELEASE SAVEPOINT persist_proof")
    leftover = [
        row for row in stored_alerts(conn) if row["batch_id"] == PERSIST_BATCH_ID
    ]
    if leftover:
        errors.append("Persist proof: proof rows remained after rollback.")
    return errors


def format_summary(summary: dict[str, Any]) -> str:
    scopes = ",".join(summary["scopes"]) or "none"
    return (
        f"snapshot_at={summary['snapshot_at'].isoformat()}  "
        f"inserted={summary['inserted']}  "
        f"alerts={summary['alerts']}  "
        f"scopes={scopes}  "
        f"min_sample={MIN_SAMPLE_SIZE}  "
        f"min_delta={DELTA_THRESHOLD}  "
        f"rule={THRESHOLD_RULE}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the rule, prove a rolled-back delay spike, and require a second publish to keep the same alerts",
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
            summary = publish_alerts(conn)
        except SnapshotNotPublished as exc:
            conn.rollback()
            raise SystemExit(str(exc)) from exc
        print(f"action=published  {format_summary(summary)}")
        if not args.check:
            conn.commit()
            return 0

        errors = verify_candidates(conn)
        errors.extend(prove_spike(conn))
        errors.extend(prove_alert_persists(conn))
        if errors:
            conn.rollback()
            print("delay anomaly check failed:")
            for message in errors:
                print(f"  {message}")
            return 1
        signature = _signature(stored_alerts(conn))
        conn.commit()
        again = publish_alerts(conn)
        if _signature(stored_alerts(conn)) != signature:
            conn.rollback()
            print("delay anomaly check failed:")
            print("  Publishing the same snapshot a second time changed the alerts.")
            return 1
        if again["inserted"] != 0:
            conn.rollback()
            print("delay anomaly check failed:")
            print("  Publishing the same snapshot a second time inserted another alert.")
            return 1
        conn.commit()
        print("delay anomaly check ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
