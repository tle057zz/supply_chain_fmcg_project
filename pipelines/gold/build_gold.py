#!/usr/bin/env python3
"""Day 4.1–4.2 — Build Gold dims/facts + KPIs from validated Silver.

Publishes:

  - gold.dim_date / dim_product / dim_shipping_mode / dim_market_region
  - gold.fact_orders / fact_order_items / fact_shipping_outcomes
  - gold.kpi_totals / kpi_by_market_mode (catalog v0)
  - gold.chart_* pandas grains for Overview and Order & Logistics
  - gold.delivery_risk_publish / feature_delivery_risk (open-order baseline)
  - gold.publish_runs + gold.current_snapshot (UI freshness contract)

Source: silver.order_events + silver.shipping_outcomes (valid rows only).
Idempotent on silver_fingerprint (hash of silver.publish_batches).
Use --replace to rebuild even when the fingerprint is unchanged.

Examples:
  python3 pipelines/gold/build_gold.py
  python3 pipelines/gold/build_gold.py --replace
  python3 pipelines/gold/build_gold.py --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[2]
GOLD_DIR = Path(__file__).resolve().parent
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"
DDL_DIMS_FACTS = GOLD_DIR / "001_gold_dims_facts.sql"
DDL_KPIS = GOLD_DIR / "002_gold_kpis.sql"
DDL_SNAPSHOT = GOLD_DIR / "003_gold_snapshot.sql"
DDL_RISK = GOLD_DIR / "004_gold_delivery_risk.sql"
DDL_ALERTS = GOLD_DIR / "005_gold_business_alerts.sql"
DDL_RECOMMENDATIONS = GOLD_DIR / "006_gold_recommendations.sql"
DDL_DECISIONS = GOLD_DIR / "007_gold_decisions.sql"
DDL_CHARTS = GOLD_DIR / "008_gold_charts.sql"

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_db_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(
            f"Missing env file: {path}\n"
            "Copy Render credentials into pipelines/ingestion/.db_env "
            "(gitignored) or pass --dsn."
        )
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip().lower()] = value.strip()
    return values


def resolve_dsn(env: dict[str, str], dsn_override: str | None) -> str:
    dsn = dsn_override or env.get("external database url") or env.get("database url")
    if not dsn:
        raise SystemExit(
            "No External Database URL found in .db_env. "
            "Add 'External Database URL: postgresql://...' or pass --dsn."
        )
    parsed = urlparse(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")
    return urlunparse(parsed._replace(query=urlencode(query)))


def redacted_host(dsn: str) -> str:
    parsed = urlparse(dsn)
    host = parsed.hostname or "?"
    db = (parsed.path or "/").lstrip("/") or "?"
    return f"{host}/{db}"


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_DIMS_FACTS.read_text(encoding="utf-8"))
        cur.execute(DDL_KPIS.read_text(encoding="utf-8"))
        cur.execute(DDL_SNAPSHOT.read_text(encoding="utf-8"))
        cur.execute(DDL_RISK.read_text(encoding="utf-8"))
        cur.execute(DDL_ALERTS.read_text(encoding="utf-8"))
        cur.execute(DDL_RECOMMENDATIONS.read_text(encoding="utf-8"))
        cur.execute(DDL_DECISIONS.read_text(encoding="utf-8"))
        cur.execute(DDL_CHARTS.read_text(encoding="utf-8"))
    conn.commit()


def silver_fingerprint(conn) -> str | None:
    """Stable hash of the Silver publish ledger. None if Silver is empty."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT batch_id, event_type, bronze_checksum, row_count
            FROM silver.publish_batches
            ORDER BY batch_id
            """
        )
        rows = cur.fetchall()
    if not rows:
        return None
    payload = json.dumps(rows, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def latest_run(conn, fingerprint: str) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT *
            FROM gold.publish_runs
            WHERE silver_fingerprint = %s
            ORDER BY run_id DESC
            LIMIT 1
            """,
            (fingerprint,),
        )
        return cur.fetchone()


def truncate_gold(conn) -> None:
    with conn.cursor() as cur:
        # KPIs + facts first, then dims. Keep publish_runs history.
        cur.execute(
            """
            TRUNCATE TABLE
              gold.chart_by_market_mode,
              gold.chart_monthly_orders,
              gold.chart_monthly_late,
              gold.chart_by_region,
              gold.chart_daily,
              gold.chart_publish,
              gold.feature_delivery_risk,
              gold.delivery_risk_publish,
              gold.kpi_by_market_mode,
              gold.kpi_totals,
              gold.fact_shipping_outcomes,
              gold.fact_order_items,
              gold.fact_orders,
              gold.dim_market_region,
              gold.dim_shipping_mode,
              gold.dim_product,
              gold.dim_date
            RESTART IDENTITY
            """
        )


def _delivery_risk():
    import score_delivery_risk

    return score_delivery_risk


def _publish_scores(conn) -> dict[str, Any]:
    try:
        summary = _delivery_risk().publish_delivery_risk(conn)
    except _delivery_risk().SnapshotNotPublished as exc:
        raise SystemExit(str(exc)) from exc
    print(f"delivery risk: {_delivery_risk().format_summary(summary)}")
    return summary


def _chart_metrics():
    import publish_chart_metrics

    return publish_chart_metrics


def _publish_charts(conn) -> dict[str, Any]:
    try:
        summary = _chart_metrics().publish_chart_metrics(conn)
    except _chart_metrics().SnapshotNotPublished as exc:
        raise SystemExit(str(exc)) from exc
    print(f"chart metrics: {_chart_metrics().format_summary(summary)}")
    return summary


def kpi_tables_empty(conn) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*)::bigint FROM gold.kpi_totals")
        return int(cur.fetchone()[0]) == 0


def facts_present(conn) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*)::bigint FROM gold.fact_order_items")
        return int(cur.fetchone()[0]) > 0


def build_kpis(
    conn,
    *,
    snapshot_at: datetime,
    fingerprint: str,
) -> dict[str, int]:
    """Publish catalog KPIs from Gold facts. Returns row counts."""
    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE gold.kpi_by_market_mode, gold.kpi_totals")

        cur.execute(
            """
            INSERT INTO gold.kpi_by_market_mode (
                market, shipping_mode, snapshot_at,
                orders, units, revenue, profit,
                outcome_count, late_count, late_shipping_rate
            )
            WITH commercial AS (
                SELECT
                    coalesce(o.market, 'UNKNOWN') AS market,
                    coalesce(i.shipping_mode, 'UNKNOWN') AS shipping_mode,
                    count(DISTINCT i.order_id)::bigint AS orders,
                    coalesce(sum(i.order_item_quantity), 0)::bigint AS units,
                    coalesce(sum(i.order_item_total), 0) AS revenue,
                    coalesce(sum(i.order_profit), 0) AS profit
                FROM gold.fact_order_items i
                JOIN gold.fact_orders o ON o.order_id = i.order_id
                GROUP BY 1, 2
            ),
            shipping AS (
                SELECT
                    coalesce(o.market, 'UNKNOWN') AS market,
                    coalesce(s.shipping_mode, 'UNKNOWN') AS shipping_mode,
                    count(*)::bigint AS outcome_count,
                    count(*) FILTER (
                        WHERE s.late_delivery_risk IS TRUE
                    )::bigint AS late_count
                FROM gold.fact_shipping_outcomes s
                -- Overlapping replay windows can release an outcome before its order batch.
                -- Keep it in the UNKNOWN market until the order is available.
                LEFT JOIN gold.fact_orders o ON o.order_id = s.order_id
                GROUP BY 1, 2
            )
            SELECT
                coalesce(c.market, s.market) AS market,
                coalesce(c.shipping_mode, s.shipping_mode) AS shipping_mode,
                %s AS snapshot_at,
                coalesce(c.orders, 0),
                coalesce(c.units, 0),
                coalesce(c.revenue, 0),
                coalesce(c.profit, 0),
                coalesce(s.outcome_count, 0),
                coalesce(s.late_count, 0),
                CASE
                    WHEN coalesce(s.outcome_count, 0) = 0 THEN NULL
                    ELSE coalesce(s.late_count, 0)::numeric
                         / s.outcome_count::numeric
                END
            FROM commercial c
            FULL OUTER JOIN shipping s
              ON c.market = s.market
             AND c.shipping_mode = s.shipping_mode
            """,
            (snapshot_at,),
        )
        by_market_mode_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.kpi_totals (
                snapshot_at, silver_fingerprint,
                orders, units, revenue, profit,
                outcome_count, late_count, late_shipping_rate
            )
            SELECT
                %s,
                %s,
                (SELECT count(*)::bigint FROM gold.fact_orders),
                (
                    SELECT coalesce(sum(order_item_quantity), 0)::bigint
                    FROM gold.fact_order_items
                ),
                (
                    SELECT coalesce(sum(order_item_total), 0)
                    FROM gold.fact_order_items
                ),
                (
                    SELECT coalesce(sum(order_profit), 0)
                    FROM gold.fact_order_items
                ),
                (SELECT count(*)::bigint FROM gold.fact_shipping_outcomes),
                (
                    SELECT count(*)::bigint
                    FROM gold.fact_shipping_outcomes
                    WHERE late_delivery_risk IS TRUE
                ),
                CASE
                    WHEN (SELECT count(*) FROM gold.fact_shipping_outcomes) = 0
                    THEN 0
                    ELSE (
                        SELECT count(*)::numeric
                        FROM gold.fact_shipping_outcomes
                        WHERE late_delivery_risk IS TRUE
                    ) / (SELECT count(*)::numeric FROM gold.fact_shipping_outcomes)
                END
            """,
            (snapshot_at, fingerprint),
        )
        totals_rows = cur.rowcount

    return {
        "kpi_totals": totals_rows,
        "kpi_by_market_mode": by_market_mode_rows,
    }


def build_dims_and_facts(conn) -> dict[str, int]:
    """Load dims then facts from Silver. Returns row counts per table."""
    with conn.cursor() as cur:
        # --- dims ---
        cur.execute(
            """
            INSERT INTO gold.dim_date (
                date_key, year, quarter, month, month_name, day,
                day_of_week, day_name, week_of_year, is_weekend
            )
            SELECT
                d AS date_key,
                EXTRACT(YEAR FROM d)::int,
                EXTRACT(QUARTER FROM d)::int,
                EXTRACT(MONTH FROM d)::int,
                to_char(d, 'FMMonth'),
                EXTRACT(DAY FROM d)::int,
                EXTRACT(ISODOW FROM d)::int,
                to_char(d, 'FMDay'),
                EXTRACT(WEEK FROM d)::int,
                EXTRACT(ISODOW FROM d)::int >= 6
            FROM (
                SELECT DISTINCT order_date::date AS d
                FROM silver.order_events
                WHERE order_date IS NOT NULL
                UNION
                SELECT DISTINCT shipping_date::date AS d
                FROM silver.shipping_outcomes
                WHERE shipping_date IS NOT NULL
            ) dates
            """
        )
        dim_date_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.dim_product (
                product_card_id, product_name, product_price
            )
            SELECT DISTINCT ON (product_card_id)
                product_card_id,
                product_name,
                product_price
            FROM silver.order_events
            WHERE product_card_id IS NOT NULL
            ORDER BY product_card_id, product_name NULLS LAST
            """
        )
        dim_product_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.dim_shipping_mode (shipping_mode)
            SELECT DISTINCT shipping_mode
            FROM (
                SELECT shipping_mode FROM silver.order_events
                UNION
                SELECT shipping_mode FROM silver.shipping_outcomes
            ) modes
            WHERE shipping_mode IS NOT NULL
            """
        )
        dim_shipping_mode_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.dim_market_region (
                market_region_key, market, order_region, order_country
            )
            SELECT DISTINCT ON (market, order_region)
                market
                  || '|'
                  || coalesce(order_region, '')
                  AS market_region_key,
                market,
                order_region,
                order_country
            FROM silver.order_events
            WHERE market IS NOT NULL
            ORDER BY market, order_region, order_country NULLS LAST
            """
        )
        dim_market_region_rows = cur.rowcount

        # --- facts ---
        cur.execute(
            """
            INSERT INTO gold.fact_orders (
                order_id, order_date_key, customer_id, order_status,
                shipping_mode, market_region_key, market, order_region,
                order_country, item_count, units, revenue, profit,
                days_for_shipment_scheduled, source_batch_id
            )
            SELECT
                order_id,
                min(order_date)::date AS order_date_key,
                min(customer_id) AS customer_id,
                min(order_status) AS order_status,
                min(shipping_mode) AS shipping_mode,
                CASE
                  WHEN min(market) IS NULL THEN NULL
                  ELSE min(market) || '|' || coalesce(min(order_region), '')
                END AS market_region_key,
                min(market) AS market,
                min(order_region) AS order_region,
                min(order_country) AS order_country,
                count(*)::int AS item_count,
                coalesce(sum(order_item_quantity), 0)::int AS units,
                coalesce(sum(order_item_total), 0) AS revenue,
                coalesce(sum(order_profit), 0) AS profit,
                min(days_for_shipment_scheduled) AS days_for_shipment_scheduled,
                min(batch_id) AS source_batch_id
            FROM silver.order_events
            WHERE order_id IS NOT NULL
              AND order_date IS NOT NULL
            GROUP BY order_id
            """
        )
        fact_orders_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.fact_order_items (
                order_item_id, order_id, order_date_key, product_card_id,
                shipping_mode, market_region_key, customer_id, order_status,
                order_item_quantity, order_item_total, order_profit, sales,
                days_for_shipment_scheduled, source_batch_id
            )
            SELECT
                order_item_id,
                order_id,
                order_date::date,
                product_card_id,
                shipping_mode,
                CASE
                  WHEN market IS NULL THEN NULL
                  ELSE market || '|' || coalesce(order_region, '')
                END,
                customer_id,
                order_status,
                order_item_quantity,
                order_item_total,
                order_profit,
                sales,
                days_for_shipment_scheduled,
                batch_id
            FROM silver.order_events
            WHERE order_item_id IS NOT NULL
              AND order_id IS NOT NULL
              AND order_date IS NOT NULL
            """
        )
        fact_order_items_rows = cur.rowcount

        cur.execute(
            """
            INSERT INTO gold.fact_shipping_outcomes (
                order_item_id, order_id, order_date_key, shipping_date_key,
                shipping_mode, days_for_shipment_scheduled,
                days_for_shipping_real, delivery_status, late_delivery_risk,
                source_batch_id
            )
            SELECT
                order_item_id,
                order_id,
                order_date::date,
                shipping_date::date,
                shipping_mode,
                days_for_shipment_scheduled,
                days_for_shipping_real,
                delivery_status,
                late_delivery_risk,
                batch_id
            FROM silver.shipping_outcomes
            WHERE order_item_id IS NOT NULL
              AND order_id IS NOT NULL
            """
        )
        fact_shipping_outcomes_rows = cur.rowcount

    return {
        "dim_date": dim_date_rows,
        "dim_product": dim_product_rows,
        "dim_shipping_mode": dim_shipping_mode_rows,
        "dim_market_region": dim_market_region_rows,
        "fact_orders": fact_orders_rows,
        "fact_order_items": fact_order_items_rows,
        "fact_shipping_outcomes": fact_shipping_outcomes_rows,
    }


def record_run(
    conn,
    *,
    fingerprint: str,
    snapshot_at: datetime,
    counts: dict[str, int],
    notes: str,
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO gold.publish_runs (
                silver_fingerprint, built_at, snapshot_at,
                dim_date_rows, dim_product_rows, dim_shipping_mode_rows,
                dim_market_region_rows, fact_orders_rows,
                fact_order_items_rows, fact_shipping_outcomes_rows, notes
            )
            VALUES (
                %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s
            )
            ON CONFLICT (silver_fingerprint) DO UPDATE SET
                built_at = EXCLUDED.built_at,
                snapshot_at = EXCLUDED.snapshot_at,
                dim_date_rows = EXCLUDED.dim_date_rows,
                dim_product_rows = EXCLUDED.dim_product_rows,
                dim_shipping_mode_rows = EXCLUDED.dim_shipping_mode_rows,
                dim_market_region_rows = EXCLUDED.dim_market_region_rows,
                fact_orders_rows = EXCLUDED.fact_orders_rows,
                fact_order_items_rows = EXCLUDED.fact_order_items_rows,
                fact_shipping_outcomes_rows = EXCLUDED.fact_shipping_outcomes_rows,
                notes = EXCLUDED.notes
            RETURNING run_id
            """,
            (
                fingerprint,
                utc_now(),
                snapshot_at,
                counts["dim_date"],
                counts["dim_product"],
                counts["dim_shipping_mode"],
                counts["dim_market_region"],
                counts["fact_orders"],
                counts["fact_order_items"],
                counts["fact_shipping_outcomes"],
                notes,
            ),
        )
        return int(cur.fetchone()[0])


def summarize(conn) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT 'dim_date' AS name, count(*)::bigint AS n FROM gold.dim_date
            UNION ALL SELECT 'dim_product', count(*)::bigint FROM gold.dim_product
            UNION ALL SELECT 'dim_shipping_mode', count(*)::bigint
              FROM gold.dim_shipping_mode
            UNION ALL SELECT 'dim_market_region', count(*)::bigint
              FROM gold.dim_market_region
            UNION ALL SELECT 'fact_orders', count(*)::bigint FROM gold.fact_orders
            UNION ALL SELECT 'fact_order_items', count(*)::bigint
              FROM gold.fact_order_items
            UNION ALL SELECT 'fact_shipping_outcomes', count(*)::bigint
              FROM gold.fact_shipping_outcomes
            UNION ALL SELECT 'kpi_totals', count(*)::bigint FROM gold.kpi_totals
            UNION ALL SELECT 'kpi_by_market_mode', count(*)::bigint
              FROM gold.kpi_by_market_mode
            UNION ALL SELECT 'publish_runs', count(*)::bigint
              FROM gold.publish_runs
            ORDER BY 1
            """
        )
        counts = {r["name"]: int(r["n"]) for r in cur.fetchall()}

        cur.execute(
            """
            SELECT
              orders, units, revenue, profit,
              outcome_count, late_count, late_shipping_rate, snapshot_at
            FROM gold.kpi_totals
            ORDER BY snapshot_at DESC
            LIMIT 1
            """
        )
        kpi_totals = cur.fetchone()

        cur.execute(
            """
            SELECT
              market, shipping_mode, orders, units, revenue, profit,
              outcome_count, late_count, late_shipping_rate
            FROM gold.kpi_by_market_mode
            ORDER BY market, shipping_mode
            """
        )
        kpi_slices = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT snapshot_at, silver_fingerprint, run_id
            FROM gold.publish_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        )
        latest = cur.fetchone()

        cur.execute("SELECT * FROM gold.current_snapshot")
        current = cur.fetchone()

    def _numify(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row:
            return None
        out = dict(row)
        for k, v in list(out.items()):
            if hasattr(v, "as_tuple"):
                out[k] = float(v)
        return out

    return {
        "counts": counts,
        "kpi_totals": _numify(dict(kpi_totals) if kpi_totals else None),
        "kpi_slices": [_numify(r) for r in kpi_slices],
        "latest": dict(latest) if latest else None,
        "current_snapshot": _numify(dict(current) if current else None),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Rebuild Gold even when silver_fingerprint is unchanged",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--skip-ddl", action="store_true")
    args = parser.parse_args()

    env = parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    print(f"Connecting to {redacted_host(dsn)}")

    try:
        conn = psycopg2.connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc

    try:
        conn.autocommit = False
        if not args.skip_ddl:
            print("Applying Gold DDL (dims + facts + KPIs + snapshot view)...")
            apply_ddl(conn)

        fingerprint = silver_fingerprint(conn)
        if not fingerprint:
            raise SystemExit(
                "No silver.publish_batches rows — run Silver publish first "
                "(./pipelines/silver/run_build_silver.sh --all)"
            )

        existing = latest_run(conn, fingerprint)
        if existing and not args.replace:
            # 4.1 → 4.2 upgrade: facts exist but KPI tables empty.
            if kpi_tables_empty(conn) and facts_present(conn):
                if args.dry_run:
                    print(
                        json.dumps(
                            {
                                "action": "would_publish_kpis_only",
                                "silver_fingerprint": fingerprint,
                            },
                            indent=2,
                        )
                    )
                    return 0
                snapshot_at = existing["snapshot_at"]
                if snapshot_at.tzinfo is None:
                    snapshot_at = snapshot_at.replace(tzinfo=timezone.utc)
                kpi_counts = build_kpis(
                    conn, snapshot_at=snapshot_at, fingerprint=fingerprint
                )
                _publish_scores(conn)
                _publish_charts(conn)
                conn.commit()
                print(
                    f"action=published_kpis_only  "
                    f"run_id={existing['run_id']}  "
                    f"kpi_totals={kpi_counts['kpi_totals']}  "
                    f"kpi_by_market_mode={kpi_counts['kpi_by_market_mode']}"
                )
                summary = summarize(conn)
                _print_summary(summary)
                return 0

            if not _chart_metrics().charts_published(conn):
                if args.dry_run:
                    print(
                        json.dumps(
                            {
                                "action": "would_publish_chart_metrics",
                                "silver_fingerprint": fingerprint,
                            },
                            indent=2,
                        )
                    )
                    return 0
                _publish_charts(conn)
                conn.commit()
                print(
                    f"action=published_chart_metrics  "
                    f"run_id={existing['run_id']}  "
                    f"snapshot_at={existing['snapshot_at'].isoformat()}"
                )
                summary = summarize(conn)
                _print_summary(summary)
                return 0

            if not _delivery_risk().scores_published(conn):
                if args.dry_run:
                    print(
                        json.dumps(
                            {
                                "action": "would_publish_delivery_risk",
                                "silver_fingerprint": fingerprint,
                            },
                            indent=2,
                        )
                    )
                    return 0
                _publish_scores(conn)
                conn.commit()
                print(
                    f"action=published_delivery_risk  "
                    f"run_id={existing['run_id']}  "
                    f"snapshot_at={existing['snapshot_at'].isoformat()}"
                )
                summary = summarize(conn)
                _print_summary(summary)
                return 0

            print(
                f"action=skipped  silver_fingerprint={fingerprint[:12]}…  "
                f"run_id={existing['run_id']}  "
                f"snapshot_at={existing['snapshot_at'].isoformat()}"
            )
            summary = summarize(conn)
            _print_summary(summary)
            return 0

        if args.dry_run:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT count(*)::bigint AS n FROM silver.order_events")
                orders_n = int(cur.fetchone()["n"])
                cur.execute(
                    "SELECT count(*)::bigint AS n FROM silver.shipping_outcomes"
                )
                outcomes_n = int(cur.fetchone()["n"])
            print(
                json.dumps(
                    {
                        "action": "would_rebuild" if existing else "would_publish",
                        "silver_fingerprint": fingerprint,
                        "silver_order_events": orders_n,
                        "silver_shipping_outcomes": outcomes_n,
                        "replace": bool(existing),
                    },
                    indent=2,
                )
            )
            return 0

        started = time.time()
        snapshot_at = utc_now()
        truncate_gold(conn)
        counts = build_dims_and_facts(conn)
        kpi_counts = build_kpis(
            conn, snapshot_at=snapshot_at, fingerprint=fingerprint
        )
        counts.update(kpi_counts)
        notes = "replaced prior gold publish" if existing else "published"
        run_id = record_run(
            conn,
            fingerprint=fingerprint,
            snapshot_at=snapshot_at,
            counts=counts,
            notes=notes,
        )
        _publish_scores(conn)
        _publish_charts(conn)
        conn.commit()

        print(
            f"action={'replaced' if existing else 'published'}  "
            f"run_id={run_id}  "
            f"silver_fingerprint={fingerprint[:12]}…  "
            f"snapshot_at={snapshot_at.strftime('%Y-%m-%dT%H:%M:%SZ')}  "
            f"seconds={round(time.time() - started, 2)}"
        )
        for name in (
            "dim_date",
            "dim_product",
            "dim_shipping_mode",
            "dim_market_region",
            "fact_orders",
            "fact_order_items",
            "fact_shipping_outcomes",
            "kpi_totals",
            "kpi_by_market_mode",
        ):
            print(f"  {name}: {counts[name]:,}")

        summary = summarize(conn)
        _print_summary(summary)
    finally:
        conn.close()

    return 0


def _print_summary(summary: dict[str, Any]) -> None:
    print("\nGold counts:")
    for name in (
        "dim_date",
        "dim_product",
        "dim_shipping_mode",
        "dim_market_region",
        "fact_orders",
        "fact_order_items",
        "fact_shipping_outcomes",
        "kpi_totals",
        "kpi_by_market_mode",
        "publish_runs",
    ):
        print(f"  {name}: {summary['counts'].get(name, 0):,}")

    kt = summary.get("kpi_totals")
    if kt:
        print(
            "KPI totals: "
            f"orders={kt['orders']:,}  "
            f"units={kt['units']:,}  "
            f"revenue={kt['revenue']:,.2f}  "
            f"profit={kt['profit']:,.2f}  "
            f"late_rate={kt['late_shipping_rate']:.4f} "
            f"({kt['late_count']:,}/{kt['outcome_count']:,})"
        )
    slices = summary.get("kpi_slices") or []
    if slices:
        print("KPI by market × mode:")
        for row in slices:
            rate = row["late_shipping_rate"]
            rate_s = f"{rate:.4f}" if rate is not None else "n/a"
            print(
                f"  {row['market']} | {row['shipping_mode']}: "
                f"orders={row['orders']:,}  "
                f"revenue={row['revenue']:,.2f}  "
                f"profit={row['profit']:,.2f}  "
                f"late_rate={rate_s} "
                f"({row['late_count']:,}/{row['outcome_count']:,})"
            )
    cs = summary.get("current_snapshot")
    if cs:
        snap = cs["snapshot_at"]
        snap_s = snap.isoformat() if hasattr(snap, "isoformat") else str(snap)
        print(
            f"UI freshness (gold.current_snapshot): "
            f"snapshot_at={snap_s}  run_id={cs['run_id']}  "
            f"slices={cs.get('market_mode_slices', '?')}"
        )
    elif summary.get("latest"):
        latest = summary["latest"]
        snap = latest["snapshot_at"]
        snap_s = snap.isoformat() if hasattr(snap, "isoformat") else str(snap)
        print(f"Latest snapshot_at: {snap_s}  (run_id={latest['run_id']})")


if __name__ == "__main__":
    sys.exit(main())
