#!/usr/bin/env python3
"""Day 3.2–3.3 — Build typed + validated Silver from accepted Bronze batches.

Reads `bronze.ingest_batches` (status=accepted) and payload rows from
`bronze.order_events` / `bronze.shipping_outcomes`, then publishes:

  - silver.order_events / silver.shipping_outcomes  (valid rows only)
  - silver.quarantine                               (invalid rows + reason codes)
  - silver.publish_batches                          (ledger keyed by batch_id)

Typing / standardization (v0):
  - parse order/shipping dates (DataCo `M/D/YYYY H:MM`)
  - cast ids, quantities, money, day counts
  - trim text dimensions; empty string → NULL
  - canonical `order_profit` from `order_profit_per_order`
  - `late_delivery_risk` → boolean (1/0)

Validation (v0): missing keys/dates, negative qty, invalid money/late flag,
duplicate order_item_id within a batch (first wins).

Same batch_id + same bronze checksum → skip (idempotent).
Use --replace to rebuild. Use --inject-violations on an order batch to demo quarantine.

Examples:
  python3 pipelines/silver/build_silver.py --all
  python3 pipelines/silver/build_silver.py --batch-id transactions_order_2015-01-01_0001 --replace
  python3 pipelines/silver/build_silver.py --batch-id ... --replace --inject-violations
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import Json, RealDictCursor, execute_values

ROOT = Path(__file__).resolve().parents[2]
SILVER_DIR = Path(__file__).resolve().parent
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"
DDL_TYPED = SILVER_DIR / "001_silver_typed.sql"
DDL_QUARANTINE = SILVER_DIR / "002_silver_quarantine.sql"

if str(SILVER_DIR) not in sys.path:
    sys.path.insert(0, str(SILVER_DIR))

from validate_rules import (  # noqa: E402
    O_ITEM,
    X_ITEM,
    apply_duplicate_item_rules,
    inject_demo_violations,
    validate_order_row,
    validate_outcome_row,
)

DATE_FMTS = (
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
)

ORDER_SELECT_COLS = (
    "batch_id",
    "order_item_id",
    "order_id",
    "order_date",
    "order_item_quantity",
    "order_item_total",
    "order_profit_per_order",
    "sales",
    "days_for_shipment_scheduled",
    "shipping_mode",
    "market",
    "order_status",
    "order_region",
    "order_country",
    "customer_id",
    "customer_segment",
    "product_card_id",
    "product_name",
    "product_price",
)

OUTCOME_SELECT_COLS = (
    "batch_id",
    "order_item_id",
    "order_id",
    "order_date",
    "shipping_date",
    "days_for_shipment_scheduled",
    "days_for_shipping_real",
    "shipping_mode",
    "delivery_status",
    "late_delivery_risk",
)

ORDER_INSERT_COLS = (
    "batch_id",
    "order_item_id",
    "order_id",
    "order_date",
    "order_item_quantity",
    "order_item_total",
    "order_profit",
    "sales",
    "days_for_shipment_scheduled",
    "shipping_mode",
    "market",
    "order_status",
    "order_region",
    "order_country",
    "customer_id",
    "customer_segment",
    "product_card_id",
    "product_name",
    "product_price",
)

OUTCOME_INSERT_COLS = (
    "batch_id",
    "order_item_id",
    "order_id",
    "order_date",
    "shipping_date",
    "days_for_shipment_scheduled",
    "days_for_shipping_real",
    "shipping_mode",
    "delivery_status",
    "late_delivery_risk",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
        cur.execute(DDL_TYPED.read_text(encoding="utf-8"))
        cur.execute(DDL_QUARANTINE.read_text(encoding="utf-8"))
    conn.commit()


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def parse_timestamp(value: Any) -> datetime | None:
    text = clean_text(value)
    if not text:
        return None
    for fmt in DATE_FMTS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_int(value: Any) -> int | None:
    text = clean_text(value)
    if text is None:
        return None
    try:
        # Accept "1.0" style integers from float-ish source cells.
        return int(Decimal(text))
    except (InvalidOperation, ValueError):
        return None


def parse_bigint(value: Any) -> int | None:
    return parse_int(value)


def parse_numeric(value: Any) -> Decimal | None:
    text = clean_text(value)
    if text is None:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_bool01(value: Any) -> bool | None:
    text = clean_text(value)
    if text is None:
        return None
    if text in {"1", "true", "True", "t", "yes", "Y"}:
        return True
    if text in {"0", "false", "False", "f", "no", "N"}:
        return False
    return None


def type_order_row(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["batch_id"],
        parse_bigint(row.get("order_item_id")),
        parse_bigint(row.get("order_id")),
        parse_timestamp(row.get("order_date")),
        parse_int(row.get("order_item_quantity")),
        parse_numeric(row.get("order_item_total")),
        parse_numeric(row.get("order_profit_per_order")),  # canonical order_profit
        parse_numeric(row.get("sales")),
        parse_int(row.get("days_for_shipment_scheduled")),
        clean_text(row.get("shipping_mode")),
        clean_text(row.get("market")),
        clean_text(row.get("order_status")),
        clean_text(row.get("order_region")),
        clean_text(row.get("order_country")),
        parse_bigint(row.get("customer_id")),
        clean_text(row.get("customer_segment")),
        parse_bigint(row.get("product_card_id")),
        clean_text(row.get("product_name")),
        parse_numeric(row.get("product_price")),
    )


def type_outcome_row(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["batch_id"],
        parse_bigint(row.get("order_item_id")),
        parse_bigint(row.get("order_id")),
        parse_timestamp(row.get("order_date")),
        parse_timestamp(row.get("shipping_date")),
        parse_int(row.get("days_for_shipment_scheduled")),
        parse_int(row.get("days_for_shipping_real")),
        clean_text(row.get("shipping_mode")),
        clean_text(row.get("delivery_status")),
        parse_bool01(row.get("late_delivery_risk")),
    )


def split_valid_and_quarantine(
    event_type: str,
    bronze_rows: list[dict[str, Any]],
) -> tuple[list[tuple[Any, ...]], list[dict[str, Any]]]:
    """Return (valid typed rows, quarantine records)."""
    typed_rows: list[tuple[Any, ...]] = []
    reason_lists: list[list[str]] = []

    for raw in bronze_rows:
        if event_type == "order":
            typed = type_order_row(raw)
            reasons = validate_order_row(typed, raw)
        else:
            typed = type_outcome_row(raw)
            reasons = validate_outcome_row(typed, raw)
        typed_rows.append(typed)
        reason_lists.append(reasons)

    item_index = O_ITEM if event_type == "order" else X_ITEM
    apply_duplicate_item_rules(typed_rows, reason_lists, item_index=item_index)

    accepted: list[tuple[Any, ...]] = []
    quarantined: list[dict[str, Any]] = []
    for raw, typed, reasons in zip(bronze_rows, typed_rows, reason_lists):
        if reasons:
            quarantined.append(
                {
                    "batch_id": raw["batch_id"],
                    "event_type": event_type,
                    "reason_codes": reasons,
                    "order_item_id_raw": str(raw.get("order_item_id") or "") or None,
                    "order_id_raw": str(raw.get("order_id") or "") or None,
                    "payload": raw,
                }
            )
        else:
            accepted.append(typed)
    return accepted, quarantined


def list_accepted_batches(conn, batch_ids: list[str] | None) -> list[dict[str, Any]]:
    sql = """
        SELECT batch_id, event_type, checksum, row_count, release_seq
        FROM bronze.ingest_batches
        WHERE status = 'accepted'
    """
    params: tuple[Any, ...] = ()
    if batch_ids:
        sql += " AND batch_id = ANY(%s)"
        params = (batch_ids,)
    sql += " ORDER BY release_seq NULLS LAST, batch_id"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def silver_lookup(conn, batch_id: str) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT * FROM silver.publish_batches WHERE batch_id = %s",
            (batch_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def fetch_bronze_rows(conn, event_type: str, batch_id: str) -> list[dict[str, Any]]:
    if event_type == "order":
        table = "bronze.order_events"
        cols = ORDER_SELECT_COLS
    elif event_type == "shipping_outcome":
        table = "bronze.shipping_outcomes"
        cols = OUTCOME_SELECT_COLS
    else:
        raise SystemExit(f"Unsupported event_type: {event_type}")
    col_sql = ", ".join(cols)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            f"SELECT {col_sql} FROM {table} WHERE batch_id = %s",
            (batch_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def delete_silver_batch(conn, event_type: str, batch_id: str) -> None:
    table = (
        "silver.order_events"
        if event_type == "order"
        else "silver.shipping_outcomes"
    )
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {table} WHERE batch_id = %s", (batch_id,))
        cur.execute(
            "DELETE FROM silver.quarantine WHERE batch_id = %s",
            (batch_id,),
        )
        cur.execute(
            "DELETE FROM silver.publish_batches WHERE batch_id = %s",
            (batch_id,),
        )


def insert_typed_rows(
    conn,
    event_type: str,
    rows: list[tuple[Any, ...]],
) -> None:
    if not rows:
        return
    if event_type == "order":
        table = "silver.order_events"
        cols = ORDER_INSERT_COLS
    else:
        table = "silver.shipping_outcomes"
        cols = OUTCOME_INSERT_COLS
    col_sql = ", ".join(cols)
    sql = f"INSERT INTO {table} ({col_sql}) VALUES %s"
    with conn.cursor() as cur:
        execute_values(cur, sql, rows, page_size=500)


def insert_quarantine_rows(conn, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    values = [
        (
            r["batch_id"],
            r["event_type"],
            r["reason_codes"],
            r["order_item_id_raw"],
            r["order_id_raw"],
            Json(r["payload"]),
            utc_now(),
        )
        for r in rows
    ]
    sql = """
        INSERT INTO silver.quarantine (
            batch_id, event_type, reason_codes, order_item_id_raw,
            order_id_raw, payload, quarantined_at
        ) VALUES %s
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, values, page_size=500)


def record_publish(
    conn,
    *,
    batch_id: str,
    event_type: str,
    checksum: str,
    row_count: int,
    accepted_count: int,
    quarantined_count: int,
    notes: str,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO silver.publish_batches (
                batch_id, event_type, bronze_checksum, row_count,
                null_key_count, accepted_count, quarantined_count,
                published_at, notes
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::timestamptz, %s)
            """,
            (
                batch_id,
                event_type,
                checksum,
                row_count,
                quarantined_count,  # legacy column: treat as quarantine count
                accepted_count,
                quarantined_count,
                utc_now(),
                notes,
            ),
        )


def publish_one(
    conn,
    batch: dict[str, Any],
    *,
    replace: bool,
    dry_run: bool,
    inject_violations: bool,
) -> dict[str, Any]:
    batch_id = batch["batch_id"]
    event_type = batch["event_type"]
    checksum = batch["checksum"]
    existing = silver_lookup(conn, batch_id)

    # Injection demos always rebuild so quarantine evidence is fresh.
    must_replace = replace or inject_violations

    if existing and not must_replace:
        if existing["bronze_checksum"] != checksum:
            raise SystemExit(
                f"Silver checksum conflict for {batch_id}: "
                f"silver={existing['bronze_checksum']} bronze={checksum}. "
                "Pass --replace to rebuild."
            )
        return {
            "batch_id": batch_id,
            "action": "skipped",
            "reason": "already_published",
            "event_type": event_type,
            "row_count": existing["row_count"],
            "accepted_count": existing.get("accepted_count"),
            "quarantined_count": existing.get("quarantined_count"),
        }

    bronze_rows = fetch_bronze_rows(conn, event_type, batch_id)
    if len(bronze_rows) != int(batch["row_count"]):
        raise SystemExit(
            f"Bronze row mismatch for {batch_id}: "
            f"ledger={batch['row_count']} live={len(bronze_rows)}"
        )

    injected_plan: list[str] = []
    if inject_violations:
        bronze_rows, injected_plan = inject_demo_violations(bronze_rows, event_type)

    accepted, quarantined = split_valid_and_quarantine(event_type, bronze_rows)
    if len(accepted) + len(quarantined) != len(bronze_rows):
        raise SystemExit(
            f"Internal split error for {batch_id}: "
            f"accepted={len(accepted)} quarantined={len(quarantined)} "
            f"input={len(bronze_rows)}"
        )

    if dry_run:
        return {
            "batch_id": batch_id,
            "action": "would_publish",
            "event_type": event_type,
            "row_count": len(bronze_rows),
            "accepted_count": len(accepted),
            "quarantined_count": len(quarantined),
            "inject_violations": inject_violations,
            "injected_plan": injected_plan,
            "replace": bool(existing),
        }

    started = time.time()
    if existing or inject_violations:
        delete_silver_batch(conn, event_type, batch_id)
        notes = "replaced prior silver publish"
    else:
        notes = "published"
    if inject_violations:
        notes += f"; inject_violations={injected_plan}"

    insert_typed_rows(conn, event_type, accepted)
    insert_quarantine_rows(conn, quarantined)
    record_publish(
        conn,
        batch_id=batch_id,
        event_type=event_type,
        checksum=checksum,
        row_count=len(bronze_rows),
        accepted_count=len(accepted),
        quarantined_count=len(quarantined),
        notes=notes,
    )
    conn.commit()
    return {
        "batch_id": batch_id,
        "action": "replaced" if existing else "published",
        "event_type": event_type,
        "row_count": len(bronze_rows),
        "accepted_count": len(accepted),
        "quarantined_count": len(quarantined),
        "reconcile_ok": len(accepted) + len(quarantined) == len(bronze_rows),
        "inject_violations": inject_violations,
        "seconds": round(time.time() - started, 2),
    }


def summarize(conn) -> dict[str, Any]:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT 'publish_batches' AS name, count(*)::bigint AS n
            FROM silver.publish_batches
            UNION ALL
            SELECT 'order_events', count(*)::bigint FROM silver.order_events
            UNION ALL
            SELECT 'shipping_outcomes', count(*)::bigint
            FROM silver.shipping_outcomes
            UNION ALL
            SELECT 'quarantine', count(*)::bigint FROM silver.quarantine
            ORDER BY 1
            """
        )
        counts = {r["name"]: int(r["n"]) for r in cur.fetchall()}

        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE order_item_id IS NOT NULL)::bigint AS typed_item_ids,
              count(*) FILTER (WHERE order_date IS NOT NULL)::bigint AS typed_order_dates,
              coalesce(sum(order_item_quantity), 0)::bigint AS units,
              coalesce(sum(order_item_total), 0)::numeric AS revenue,
              coalesce(sum(order_profit), 0)::numeric AS profit
            FROM silver.order_events
            """
        )
        order_metrics = dict(cur.fetchone())

        cur.execute(
            """
            SELECT
              count(*)::bigint AS outcomes,
              count(*) FILTER (WHERE late_delivery_risk IS TRUE)::bigint AS late,
              count(*) FILTER (WHERE shipping_date IS NOT NULL)::bigint AS typed_ship_dates
            FROM silver.shipping_outcomes
            """
        )
        outcome_metrics = dict(cur.fetchone())

        cur.execute(
            """
            SELECT unnest(reason_codes) AS reason, count(*)::bigint AS n
            FROM silver.quarantine
            GROUP BY 1
            ORDER BY 2 DESC, 1
            """
        )
        quarantine_reasons = {r["reason"]: int(r["n"]) for r in cur.fetchall()}

    return {
        "counts": counts,
        "order_metrics": {
            k: (float(v) if isinstance(v, Decimal) else v)
            for k, v in order_metrics.items()
        },
        "outcome_metrics": outcome_metrics,
        "quarantine_reasons": quarantine_reasons,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", action="append", default=[])
    parser.add_argument(
        "--all",
        action="store_true",
        help="Publish every accepted Bronze batch",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Delete and rebuild Silver rows for the selected batch_id(s)",
    )
    parser.add_argument(
        "--inject-violations",
        action="store_true",
        help="In-memory DQ demo mutations on an order batch (does not change Bronze)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--skip-ddl", action="store_true")
    args = parser.parse_args()

    if not args.all and not args.batch_id:
        raise SystemExit("Pass --batch-id <id> and/or --all")
    if args.inject_violations and args.all:
        raise SystemExit("--inject-violations requires a single --batch-id (not --all)")
    if args.inject_violations and len(args.batch_id) != 1:
        raise SystemExit("--inject-violations requires exactly one --batch-id")

    env = parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    print(f"Connecting to {redacted_host(dsn)}")

    try:
        conn = psycopg2.connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc

    results: list[dict[str, Any]] = []
    try:
        conn.autocommit = False
        if not args.skip_ddl:
            print("Applying Silver DDL (typed + quarantine)...")
            apply_ddl(conn)

        wanted = args.batch_id or None
        batches = list_accepted_batches(conn, wanted)
        if wanted:
            found = {b["batch_id"] for b in batches}
            missing = [b for b in wanted if b not in found]
            if missing:
                raise SystemExit(
                    "batch_id not in bronze.ingest_batches (accepted): "
                    + ", ".join(missing)
                )
        if not batches:
            raise SystemExit("No accepted Bronze batches to publish")

        print(f"Selected {len(batches)} accepted Bronze batch(es)")
        for batch in batches:
            print(
                f"\n→ {batch['batch_id']} "
                f"({batch['event_type']}, ledger_rows={batch['row_count']})"
            )
            result = publish_one(
                conn,
                batch,
                replace=args.replace,
                dry_run=args.dry_run,
                inject_violations=args.inject_violations,
            )
            results.append(result)
            print(
                f"  action={result['action']}  "
                + json.dumps({k: v for k, v in result.items() if k != "action"})
            )

        if not args.dry_run:
            summary = summarize(conn)
            print("\nSilver counts:")
            for name in (
                "publish_batches",
                "order_events",
                "shipping_outcomes",
                "quarantine",
            ):
                print(f"  {name}: {summary['counts'].get(name, 0):,}")
            if summary["quarantine_reasons"]:
                print("Quarantine reasons:")
                for reason, n in summary["quarantine_reasons"].items():
                    print(f"  {reason}: {n}")
            om = summary["order_metrics"]
            print(
                "Order typed metrics: "
                f"units={om['units']:,}  "
                f"revenue={om['revenue']:,.2f}  "
                f"profit={om['profit']:,.2f}"
            )
            xm = summary["outcome_metrics"]
            late_rate = (xm["late"] / xm["outcomes"]) if xm["outcomes"] else 0
            print(
                "Outcome typed metrics: "
                f"outcomes={xm['outcomes']:,}  "
                f"late={xm['late']:,}  "
                f"late_rate={late_rate:.4f}"
            )
    finally:
        conn.close()

    published = sum(1 for r in results if r["action"] in {"published", "replaced"})
    skipped = sum(1 for r in results if r["action"] == "skipped")
    print(
        f"\nDone: {published} published/replaced, {skipped} skipped, "
        f"{len(results)} total"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
