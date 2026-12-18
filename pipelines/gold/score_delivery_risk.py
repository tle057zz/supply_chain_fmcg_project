#!/usr/bin/env python3
"""Day 8.1 — Publish baseline late-shipping risk for the current Gold snapshot.

Eligible order: a row in gold.fact_orders with no gold.fact_shipping_outcomes row
and a status other than CANCELED. The score does not read that order's shipping
days, delivery status, or late label.

Baseline, from published gold.kpi_by_market_mode for this snapshot only:
  - market × shipping mode, when that slice has at least 30 outcomes
  - otherwise the shipping mode, pooled across markets

High risk: risk_score is greater than gold.current_snapshot.late_shipping_rate.
Publishing again for the same snapshot replaces the rows. It does not change snapshot_at.

Examples:
  python3 pipelines/gold/score_delivery_risk.py
  python3 pipelines/gold/score_delivery_risk.py --check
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
DDL_RISK = GOLD_DIR / "004_gold_delivery_risk.sql"

MIN_SAMPLE_SIZE = 30
EXCLUDED_ORDER_STATUS = "CANCELED"
MODEL_VERSION = "shipping_mode_late_rate_v1"
THRESHOLD_RULE = "risk_score_gt_snapshot_late_rate"
RATE_SCALE = Decimal("0.00000001")
PROBE_MIN_SAMPLE = 1_000_000

SCORED_SQL = """
WITH params AS (
    SELECT snapshot_at, late_shipping_rate AS threshold_rate
    FROM gold.current_snapshot
),
slices AS (
    SELECT
        market,
        shipping_mode,
        outcome_count,
        late_count,
        late_shipping_rate
    FROM gold.kpi_by_market_mode
    WHERE snapshot_at = (SELECT snapshot_at FROM params)
),
modes AS (
    SELECT
        shipping_mode,
        sum(outcome_count)::bigint AS outcome_count,
        sum(late_count)::bigint AS late_count,
        CASE
            WHEN sum(outcome_count) = 0 THEN NULL
            ELSE sum(late_count)::numeric / sum(outcome_count)::numeric
        END AS late_shipping_rate
    FROM slices
    GROUP BY shipping_mode
),
open_orders AS (
    SELECT
        o.order_id,
        o.market,
        coalesce(o.market, 'UNKNOWN') AS market_key,
        o.shipping_mode,
        o.revenue
    FROM gold.fact_orders o
    WHERE o.shipping_mode IS NOT NULL
      AND o.order_status IS DISTINCT FROM 'CANCELED'
      AND NOT EXISTS (
          SELECT 1
          FROM gold.fact_shipping_outcomes s
          WHERE s.order_id = o.order_id
      )
),
scored AS (
    SELECT
        p.snapshot_at,
        o.order_id,
        o.market,
        o.shipping_mode,
        o.revenue,
        CASE
            WHEN coalesce(sl.outcome_count, 0) >= %(min_sample)s
                THEN sl.late_shipping_rate
            ELSE m.late_shipping_rate
        END AS raw_score,
        CASE
            WHEN coalesce(sl.outcome_count, 0) >= %(min_sample)s
                THEN 'market_mode'
            ELSE 'shipping_mode'
        END AS baseline_scope,
        CASE
            WHEN coalesce(sl.outcome_count, 0) >= %(min_sample)s
                THEN sl.outcome_count
            ELSE m.outcome_count
        END AS baseline_outcome_count,
        CASE
            WHEN coalesce(sl.outcome_count, 0) >= %(min_sample)s
                THEN sl.late_count
            ELSE m.late_count
        END AS baseline_late_count,
        p.threshold_rate
    FROM open_orders o
    JOIN modes m
      ON m.shipping_mode = o.shipping_mode
     AND m.outcome_count > 0
    LEFT JOIN slices sl
      ON sl.market = o.market_key
     AND sl.shipping_mode = o.shipping_mode
    CROSS JOIN params p
)
SELECT
    snapshot_at,
    order_id,
    market,
    shipping_mode,
    revenue,
    raw_score::numeric(12, 8) AS risk_score,
    baseline_scope,
    baseline_outcome_count,
    baseline_late_count,
    threshold_rate,
    (raw_score::numeric(12, 8) > threshold_rate) AS above_threshold
FROM scored
WHERE raw_score IS NOT NULL
"""

INSERT_SQL = f"""
INSERT INTO gold.feature_delivery_risk (
    snapshot_at, order_id, market, shipping_mode, revenue,
    risk_score, baseline_scope, baseline_outcome_count, baseline_late_count,
    threshold_rate, above_threshold, model_version, min_sample_size, threshold_rule
)
SELECT
    snapshot_at,
    order_id,
    market,
    shipping_mode,
    revenue,
    risk_score,
    baseline_scope,
    baseline_outcome_count,
    baseline_late_count,
    threshold_rate,
    above_threshold,
    %(model_version)s,
    %(min_sample)s,
    %(threshold_rule)s
FROM (
{SCORED_SQL}
) AS scored_rows
"""


class SnapshotNotPublished(RuntimeError):
    """gold.current_snapshot has no row."""


def _rate(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)


def choose_scope(outcome_count: int | None, min_sample: int) -> str:
    if outcome_count is not None and outcome_count >= min_sample:
        return "market_mode"
    return "shipping_mode"


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_RISK.read_text(encoding="utf-8"))
    conn.commit()


def scores_published(conn) -> bool:
    """True when the current snapshot already has a delivery-risk publish row."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM gold.delivery_risk_publish p
            JOIN gold.current_snapshot c ON c.snapshot_at = p.snapshot_at
            LIMIT 1
            """
        )
        return cur.fetchone() is not None


def _snapshot(conn) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            cur.execute(
                """
                SELECT snapshot_at, late_shipping_rate
                FROM gold.current_snapshot
                """
            )
            row = cur.fetchone()
        except psycopg2.Error as exc:
            raise SnapshotNotPublished(
                "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
            ) from exc
    if row is None or row["snapshot_at"] is None or row["late_shipping_rate"] is None:
        raise SnapshotNotPublished(
            "Gold snapshot is not published. Run ./pipelines/gold/run_build_gold.sh."
        )
    return dict(row)


def publish_delivery_risk(conn, *, min_sample: int = MIN_SAMPLE_SIZE) -> dict[str, Any]:
    """Replace delivery-risk rows for the current snapshot. Does not commit."""
    snapshot = _snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    params = {
        "min_sample": min_sample,
        "model_version": MODEL_VERSION,
        "threshold_rule": THRESHOLD_RULE,
    }
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "DELETE FROM gold.feature_delivery_risk WHERE snapshot_at = %s",
            (snapshot_at,),
        )
        cur.execute(
            "DELETE FROM gold.delivery_risk_publish WHERE snapshot_at = %s",
            (snapshot_at,),
        )
        cur.execute(INSERT_SQL, params)
        cur.execute(
            """
            INSERT INTO gold.delivery_risk_publish (
                snapshot_at, model_version, min_sample_size, threshold_rule,
                threshold_rate, scored_orders, above_threshold_orders
            )
            SELECT
                %s,
                %s,
                %s,
                %s,
                %s,
                count(*)::integer,
                count(*) FILTER (WHERE above_threshold)::integer
            FROM gold.feature_delivery_risk
            WHERE snapshot_at = %s
            """,
            (
                snapshot_at,
                MODEL_VERSION,
                min_sample,
                THRESHOLD_RULE,
                snapshot["late_shipping_rate"],
                snapshot_at,
            ),
        )
        cur.execute(
            """
            SELECT
                scored_orders,
                above_threshold_orders,
                threshold_rate
            FROM gold.delivery_risk_publish
            WHERE snapshot_at = %s
            """,
            (snapshot_at,),
        )
        header = dict(cur.fetchone())
        cur.execute(
            """
            SELECT baseline_scope, count(*)::integer AS n
            FROM gold.feature_delivery_risk
            WHERE snapshot_at = %s
            GROUP BY baseline_scope
            """,
            (snapshot_at,),
        )
        scopes = {row["baseline_scope"]: int(row["n"]) for row in cur.fetchall()}
        cur.execute(
            """
            SELECT count(*)::integer AS n
            FROM gold.fact_orders o
            WHERE NOT EXISTS (
                SELECT 1
                FROM gold.fact_shipping_outcomes s
                WHERE s.order_id = o.order_id
            )
            """
        )
        open_orders = int(cur.fetchone()["n"])
    return {
        "snapshot_at": snapshot_at,
        "threshold_rate": header["threshold_rate"],
        "scored": int(header["scored_orders"]),
        "above_threshold": int(header["above_threshold_orders"]),
        "market_mode": scopes.get("market_mode", 0),
        "shipping_mode": scopes.get("shipping_mode", 0),
        "open_orders": open_orders,
        "unscored_open": open_orders - int(header["scored_orders"]),
        "min_sample_size": min_sample,
        "model_version": MODEL_VERSION,
    }


def _load_slices(conn, snapshot_at) -> dict[tuple[str, str], dict[str, Any]]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT market, shipping_mode, outcome_count, late_count, late_shipping_rate
            FROM gold.kpi_by_market_mode
            WHERE snapshot_at = %s
            """,
            (snapshot_at,),
        )
        slices: dict[tuple[str, str], dict[str, Any]] = {}
        for row in cur.fetchall():
            slices[(row["market"], row["shipping_mode"])] = {
                "outcome_count": int(row["outcome_count"]),
                "late_count": int(row["late_count"]),
                "rate": _rate(row["late_shipping_rate"]),
            }
    return slices


def _mode_rates(
    slices: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, int]] = {}
    for (_market, mode), row in slices.items():
        bucket = grouped.setdefault(mode, {"outcome_count": 0, "late_count": 0})
        bucket["outcome_count"] += row["outcome_count"]
        bucket["late_count"] += row["late_count"]
    modes: dict[str, dict[str, Any]] = {}
    for mode, bucket in grouped.items():
        rate = None
        if bucket["outcome_count"]:
            rate = _rate(Decimal(bucket["late_count"]) / Decimal(bucket["outcome_count"]))
        modes[mode] = {
            "outcome_count": bucket["outcome_count"],
            "late_count": bucket["late_count"],
            "rate": rate,
        }
    return modes


def expected_baseline(
    *,
    market: str | None,
    shipping_mode: str | None,
    slices: dict[tuple[str, str], dict[str, Any]],
    modes: dict[str, dict[str, Any]],
    min_sample: int,
) -> dict[str, Any] | None:
    """Independent copy of the score rule, used only by --check."""
    if shipping_mode is None:
        return None
    mode = modes.get(shipping_mode)
    if mode is None or mode["outcome_count"] <= 0 or mode["rate"] is None:
        return None
    market_key = market if market is not None else "UNKNOWN"
    sl = slices.get((market_key, shipping_mode))
    slice_count = None if sl is None else sl["outcome_count"]
    if choose_scope(slice_count, min_sample) == "market_mode" and sl and sl["rate"] is not None:
        return {
            "scope": "market_mode",
            "score": sl["rate"],
            "outcome_count": sl["outcome_count"],
            "late_count": sl["late_count"],
        }
    return {
        "scope": "shipping_mode",
        "score": mode["rate"],
        "outcome_count": mode["outcome_count"],
        "late_count": mode["late_count"],
    }


def _signature(conn, snapshot_at) -> tuple[Any, ...]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                order_id,
                risk_score,
                baseline_scope,
                baseline_outcome_count,
                baseline_late_count,
                above_threshold,
                revenue
            FROM gold.feature_delivery_risk
            WHERE snapshot_at = %s
            ORDER BY order_id
            """,
            (snapshot_at,),
        )
        rows = tuple(tuple(row) for row in cur.fetchall())
        cur.execute(
            """
            SELECT scored_orders, above_threshold_orders, threshold_rate, model_version
            FROM gold.delivery_risk_publish
            WHERE snapshot_at = %s
            """,
            (snapshot_at,),
        )
        header = cur.fetchone()
    return (header, rows)


def verify_delivery_risk(conn) -> list[str]:
    """Return human-readable failures. Empty means the publish matches the rule."""
    errors: list[str] = []
    if choose_scope(29, MIN_SAMPLE_SIZE) != "shipping_mode":
        errors.append("choose_scope(29) must fall back to shipping_mode.")
    if choose_scope(30, MIN_SAMPLE_SIZE) != "market_mode":
        errors.append("choose_scope(30) must use market_mode.")
    if choose_scope(None, MIN_SAMPLE_SIZE) != "shipping_mode":
        errors.append("choose_scope(None) must fall back to shipping_mode.")

    snapshot = _snapshot(conn)
    snapshot_at = snapshot["snapshot_at"]
    threshold = _rate(snapshot["late_shipping_rate"])
    slices = _load_slices(conn, snapshot_at)
    modes = _mode_rates(slices)

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT *
            FROM gold.delivery_risk_publish
            WHERE snapshot_at = %s
            """,
            (snapshot_at,),
        )
        header = cur.fetchone()
        if header is None:
            return ["No gold.delivery_risk_publish row for the current snapshot."]
        if header["model_version"] != MODEL_VERSION:
            errors.append(f"model_version is {header['model_version']!r}.")
        if int(header["min_sample_size"]) != MIN_SAMPLE_SIZE:
            errors.append(f"min_sample_size is {header['min_sample_size']}.")
        if header["threshold_rule"] != THRESHOLD_RULE:
            errors.append(f"threshold_rule is {header['threshold_rule']!r}.")
        if _rate(header["threshold_rate"]) != threshold:
            errors.append("threshold_rate does not match gold.current_snapshot.late_shipping_rate.")

        cur.execute(
            """
            SELECT count(DISTINCT r.order_id)::integer AS n
            FROM gold.feature_delivery_risk r
            JOIN gold.fact_shipping_outcomes s ON s.order_id = r.order_id
            WHERE r.snapshot_at = %s
            """,
            (snapshot_at,),
        )
        leaked = int(cur.fetchone()["n"])
        if leaked:
            errors.append(f"{leaked} scored orders already have a shipping outcome.")

        cur.execute(
            """
            SELECT count(*)::integer AS n
            FROM gold.feature_delivery_risk r
            JOIN gold.fact_orders o ON o.order_id = r.order_id
            WHERE r.snapshot_at = %s
              AND o.order_status = %s
            """,
            (snapshot_at, EXCLUDED_ORDER_STATUS),
        )
        canceled = int(cur.fetchone()["n"])
        if canceled:
            errors.append(f"{canceled} canceled orders were scored.")

        cur.execute(
            """
            SELECT
                o.order_id,
                o.order_status,
                o.market,
                o.shipping_mode,
                o.revenue,
                r.risk_score,
                r.baseline_scope,
                r.baseline_outcome_count,
                r.baseline_late_count,
                r.above_threshold,
                r.threshold_rate,
                r.market AS scored_market,
                r.shipping_mode AS scored_mode,
                r.revenue AS scored_revenue
            FROM gold.fact_orders o
            LEFT JOIN gold.feature_delivery_risk r
              ON r.order_id = o.order_id
             AND r.snapshot_at = %s
            WHERE NOT EXISTS (
                SELECT 1
                FROM gold.fact_shipping_outcomes s
                WHERE s.order_id = o.order_id
            )
            ORDER BY o.order_id
            """,
            (snapshot_at,),
        )
        open_rows = list(cur.fetchall())

        cur.execute(
            """
            SELECT order_id, market, shipping_mode, risk_score, baseline_scope,
                   baseline_outcome_count, baseline_late_count
            FROM (
            """
            + SCORED_SQL
            + """
            ) AS probe
            """,
            {"min_sample": PROBE_MIN_SAMPLE},
        )
        probe_rows = list(cur.fetchall())

    probe_scopes = {row["baseline_scope"] for row in probe_rows}
    if probe_scopes - {"shipping_mode"}:
        errors.append(
            f"Fallback probe returned scopes {sorted(probe_scopes)}; expected only shipping_mode."
        )
    if not probe_rows and open_rows:
        errors.append("Fallback probe scored no orders.")
    for row in probe_rows:
        expected = expected_baseline(
            market=row["market"],
            shipping_mode=row["shipping_mode"],
            slices=slices,
            modes=modes,
            min_sample=PROBE_MIN_SAMPLE,
        )
        if expected is None or expected["scope"] != "shipping_mode":
            errors.append(f"Fallback probe order {row['order_id']} did not use the mode rate.")
            break
        if _rate(row["risk_score"]) != expected["score"]:
            errors.append(
                f"Fallback probe order {row['order_id']} score is {row['risk_score']}, "
                f"expected {expected['score']}."
            )
            break
        if int(row["baseline_outcome_count"]) != expected["outcome_count"]:
            errors.append(f"Fallback probe order {row['order_id']} sample size does not match.")
            break

    scored = 0
    above = 0
    for row in open_rows:
        expected = expected_baseline(
            market=row["market"],
            shipping_mode=row["shipping_mode"],
            slices=slices,
            modes=modes,
            min_sample=MIN_SAMPLE_SIZE,
        )
        published = row["risk_score"] is not None
        if row["order_status"] == EXCLUDED_ORDER_STATUS:
            if published:
                errors.append(f"Canceled order {row['order_id']} was scored.")
            continue
        if expected is None:
            if published:
                errors.append(f"Order {row['order_id']} was scored without a baseline.")
            continue
        if not published:
            errors.append(f"Order {row['order_id']} is eligible and has no score.")
            continue
        scored += 1
        if row["above_threshold"]:
            above += 1
        if row["scored_market"] != row["market"] or row["scored_mode"] != row["shipping_mode"]:
            errors.append(f"Order {row['order_id']} market or mode does not match the order.")
        if Decimal(row["scored_revenue"]) != Decimal(row["revenue"]):
            errors.append(f"Order {row['order_id']} revenue does not match the order.")
        if row["baseline_scope"] != expected["scope"]:
            errors.append(
                f"Order {row['order_id']} scope is {row['baseline_scope']}, expected {expected['scope']}."
            )
        if _rate(row["risk_score"]) != expected["score"]:
            errors.append(
                f"Order {row['order_id']} score is {row['risk_score']}, expected {expected['score']}."
            )
        if int(row["baseline_outcome_count"]) != expected["outcome_count"]:
            errors.append(f"Order {row['order_id']} baseline sample size does not match.")
        if int(row["baseline_late_count"]) != expected["late_count"]:
            errors.append(f"Order {row['order_id']} baseline late count does not match.")
        score = _rate(row["risk_score"])
        flag = bool(row["above_threshold"])
        if flag != (score is not None and threshold is not None and score > threshold):
            errors.append(f"Order {row['order_id']} above_threshold does not match the threshold.")
        if _rate(row["threshold_rate"]) != threshold:
            errors.append(f"Order {row['order_id']} stored a different threshold.")

    if int(header["scored_orders"]) != scored:
        errors.append(
            f"Publish header scored_orders={header['scored_orders']} but {scored} rows matched."
        )
    if int(header["above_threshold_orders"]) != above:
        errors.append(
            "Publish header above_threshold_orders does not match the score rows."
        )
    return errors


def format_summary(summary: dict[str, Any]) -> str:
    snap = summary["snapshot_at"]
    snap_s = snap.isoformat() if hasattr(snap, "isoformat") else str(snap)
    return (
        f"snapshot_at={snap_s}  "
        f"scored={summary['scored']}  "
        f"above_threshold={summary['above_threshold']}  "
        f"market_mode={summary['market_mode']}  "
        f"shipping_mode={summary['shipping_mode']}  "
        f"open_orders={summary['open_orders']}  "
        f"unscored_open={summary['unscored_open']}  "
        f"threshold={summary['threshold_rate']}  "
        f"min_sample={summary['min_sample_size']}  "
        f"model={summary['model_version']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Publish, verify the rule, publish again, and require the same rows",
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
            summary = publish_delivery_risk(conn)
        except SnapshotNotPublished as exc:
            conn.rollback()
            raise SystemExit(str(exc)) from exc
        print(f"action=published  {format_summary(summary)}")
        if not args.check:
            conn.commit()
            return 0

        errors = verify_delivery_risk(conn)
        signature = _signature(conn, summary["snapshot_at"])
        publish_delivery_risk(conn)
        if _signature(conn, summary["snapshot_at"]) != signature:
            errors.append("Publishing the same snapshot a second time changed the scores.")
        errors.extend(verify_delivery_risk(conn))
        if errors:
            conn.rollback()
            print("delivery risk check failed:")
            for message in errors:
                print(f"  {message}")
            return 1
        conn.commit()
        print("delivery risk check ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
