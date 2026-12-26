#!/usr/bin/env python3
"""Day 3.1 — Idempotent Bronze ingest for released incoming batches.

Reads CSV + `.release.json` pairs from `data/batches/incoming/<profile>/`,
or stored payloads from `replay.batches` when `--from-replay` is set.
Verifies checksum and row_count (Day 1 batch contract), then loads into:

  - bronze.order_events          (event_type=order)
  - bronze.shipping_outcomes     (event_type=shipping_outcome)
  - bronze.ingest_batches        (ledger keyed by batch_id)

Retry of the same batch_id with the same checksum is a no-op (no duplicate rows).
Use --replace to delete and reload a batch_id. Day 1 seed tables are untouched.

Examples:
  python3 pipelines/ingestion/ingest_bronze_batch.py --batch-id transactions_order_2015-01-01_0001
  python3 pipelines/ingestion/ingest_bronze_batch.py --all
  python3 pipelines/ingestion/ingest_bronze_batch.py --batch-id ... --replace
  python3 pipelines/ingestion/ingest_bronze_batch.py --from-replay --batch-id ...
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_ENV = Path(__file__).resolve().parent / ".db_env"
DDL_PATH = Path(__file__).resolve().parent / "002_bronze_batch.sql"
DEFAULT_INCOMING = ROOT / "data" / "batches" / "incoming" / "clean"

KNOWN_SCHEMAS = {
    "order": {
        "schema_version": "bronze_order_event_v0",
        "table": "bronze.order_events",
        "columns": (
            "type",
            "days_for_shipment_scheduled",
            "benefit_per_order",
            "sales_per_customer",
            "category_id",
            "category_name",
            "customer_city",
            "customer_country",
            "customer_email",
            "customer_fname",
            "customer_id",
            "customer_lname",
            "customer_password",
            "customer_segment",
            "customer_state",
            "customer_street",
            "customer_zipcode",
            "department_id",
            "department_name",
            "latitude",
            "longitude",
            "market",
            "order_city",
            "order_country",
            "order_customer_id",
            "order_date",
            "order_id",
            "order_item_cardprod_id",
            "order_item_discount",
            "order_item_discount_rate",
            "order_item_id",
            "order_item_product_price",
            "order_item_profit_ratio",
            "order_item_quantity",
            "sales",
            "order_item_total",
            "order_profit_per_order",
            "order_region",
            "order_state",
            "order_status",
            "order_zipcode",
            "product_card_id",
            "product_category_id",
            "product_description",
            "product_image",
            "product_name",
            "product_price",
            "product_status",
            "shipping_mode",
        ),
    },
    "shipping_outcome": {
        "schema_version": "bronze_shipping_outcome_event_v0",
        "table": "bronze.shipping_outcomes",
        "columns": (
            "order_item_id",
            "order_id",
            "order_date",
            "shipping_date",
            "days_for_shipment_scheduled",
            "days_for_shipping_real",
            "shipping_mode",
            "delivery_status",
            "late_delivery_risk",
        ),
    },
}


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


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_bytes(payload: bytes) -> str:
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


def payload_bytes(batch: IncomingBatch) -> bytes:
    if batch.payload_bytes is not None:
        return batch.payload_bytes
    if batch.payload_path is None:
        raise SystemExit(f"Missing payload for {batch.batch_id}")
    return batch.payload_path.read_bytes()


def payload_text(batch: IncomingBatch) -> str:
    return payload_bytes(batch).decode("utf-8")


def count_csv_rows(path: Path) -> int:
    return count_csv_rows_text(path.read_text(encoding="utf-8"))


def count_csv_rows_text(text: str) -> int:
    reader = csv.reader(io.StringIO(text))
    next(reader, None)
    return sum(1 for _ in reader)


def read_csv_header(path: Path) -> list[str]:
    return read_csv_header_text(path.read_text(encoding="utf-8"), str(path))


def read_csv_header_text(text: str, label: str) -> list[str]:
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        raise SystemExit(f"Empty CSV (no header): {label}")
    return list(header)


@dataclass
class IncomingBatch:
    batch_id: str
    event_type: str
    schema_version: str
    checksum: str
    row_count: int
    event_time_start: str | None
    event_time_end: str | None
    release_seq: int | None
    replay_profile: str | None
    source_name: str | None
    payload_path: Path | None
    release_path: Path | None
    payload_bytes: bytes | None = None


def load_replay_batch(conn, profile: str, batch_id: str) -> IncomingBatch:
    from pipelines.replay.warehouse import fetch_batch

    row = fetch_batch(conn, profile, batch_id)
    if row is None:
        raise SystemExit(
            f"batch_id not found in replay.batches for profile {profile}: {batch_id}"
        )
    sidecar = row.get("sidecar") or {}
    if isinstance(sidecar, str):
        sidecar = json.loads(sidecar)
    return IncomingBatch(
        batch_id=str(row["batch_id"]),
        event_type=str(row["event_type"]),
        schema_version=str(row["schema_version"]),
        checksum=str(row["checksum"]),
        row_count=int(row["row_count"]),
        event_time_start=row.get("event_time_start"),
        event_time_end=row.get("event_time_end"),
        release_seq=int(row["release_seq"]),
        replay_profile=profile,
        source_name=row.get("source_name") or sidecar.get("source_name") or "transactions",
        payload_path=Path(f"{batch_id}.csv"),
        release_path=None,
        payload_bytes=row["payload"],
    )


def discover_incoming(incoming_dir: Path) -> list[IncomingBatch]:
    if not incoming_dir.is_dir():
        raise SystemExit(f"Missing incoming dir: {incoming_dir}")

    batches: list[IncomingBatch] = []
    for release_path in sorted(incoming_dir.glob("*.release.json")):
        meta = json.loads(release_path.read_text(encoding="utf-8"))
        batch_id = meta.get("batch_id")
        if not batch_id:
            raise SystemExit(f"release missing batch_id: {release_path}")

        payload_path = incoming_dir / f"{batch_id}.csv"
        if not payload_path.is_file():
            # Fall back to path recorded at release time (absolute).
            recorded = meta.get("incoming_payload")
            if recorded and Path(recorded).is_file():
                payload_path = Path(recorded)
            else:
                raise SystemExit(
                    f"Missing payload CSV for {batch_id}: expected {payload_path}"
                )

        batches.append(
            IncomingBatch(
                batch_id=batch_id,
                event_type=str(meta.get("event_type") or ""),
                schema_version=str(meta.get("schema_version") or ""),
                checksum=str(meta.get("checksum") or ""),
                row_count=int(meta.get("row_count") or -1),
                event_time_start=meta.get("event_time_start"),
                event_time_end=meta.get("event_time_end"),
                release_seq=int(meta["release_seq"]) if meta.get("release_seq") is not None else None,
                replay_profile=meta.get("replay_profile")
                or incoming_dir.name,
                source_name=meta.get("source_name") or "transactions",
                payload_path=payload_path,
                release_path=release_path,
            )
        )
    return batches


def validate_batch(batch: IncomingBatch) -> dict[str, Any]:
    if batch.event_type not in KNOWN_SCHEMAS:
        raise SystemExit(
            f"Unknown event_type for {batch.batch_id}: {batch.event_type!r}"
        )
    expected_schema = KNOWN_SCHEMAS[batch.event_type]["schema_version"]
    if batch.schema_version != expected_schema:
        raise SystemExit(
            f"schema_version mismatch for {batch.batch_id}: "
            f"got {batch.schema_version!r}, expected {expected_schema!r}"
        )
    if not batch.checksum.startswith("sha256:"):
        raise SystemExit(f"checksum must use sha256: prefix ({batch.batch_id})")

    raw = payload_bytes(batch)
    actual_checksum = sha256_bytes(raw)
    if actual_checksum != batch.checksum:
        raise SystemExit(
            f"Checksum mismatch for {batch.batch_id}:\n"
            f"  expected {batch.checksum}\n"
            f"  actual   {actual_checksum}"
        )

    text = raw.decode("utf-8")
    actual_rows = count_csv_rows_text(text)
    if actual_rows != batch.row_count:
        raise SystemExit(
            f"row_count mismatch for {batch.batch_id}: "
            f"release={batch.row_count} parsed={actual_rows}"
        )

    header = read_csv_header_text(text, batch.batch_id)
    expected_cols = list(KNOWN_SCHEMAS[batch.event_type]["columns"])
    if header != expected_cols:
        raise SystemExit(
            f"CSV header mismatch for {batch.batch_id}:\n"
            f"  expected {len(expected_cols)} cols\n"
            f"  got      {len(header)} cols\n"
            f"  first diff at index "
            f"{next((i for i, (a, b) in enumerate(zip(header, expected_cols)) if a != b), 'len')}"
        )

    if batch.event_time_start and batch.event_time_end:
        if batch.event_time_start > batch.event_time_end:
            raise SystemExit(
                f"event_time_start > event_time_end for {batch.batch_id}"
            )

    return {
        "checksum": actual_checksum,
        "row_count": actual_rows,
        "columns": expected_cols,
        "table": KNOWN_SCHEMAS[batch.event_type]["table"],
    }


def apply_ddl(conn) -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(ddl)
    conn.commit()


def ledger_lookup(conn, batch_id: str) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT * FROM bronze.ingest_batches WHERE batch_id = %s",
            (batch_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def table_batch_count(conn, table: str, batch_id: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT count(*)::bigint FROM {table} WHERE batch_id = %s",
            (batch_id,),
        )
        return int(cur.fetchone()[0])


def delete_batch_rows(conn, table: str, batch_id: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {table} WHERE batch_id = %s", (batch_id,))
        deleted = cur.rowcount
        cur.execute(
            "DELETE FROM bronze.ingest_batches WHERE batch_id = %s",
            (batch_id,),
        )
        return int(deleted)


def load_batch_rows(conn, batch: IncomingBatch, table: str, columns: list[str]) -> int:
    """COPY CSV into a temp table, then INSERT into target with batch_id."""
    col_sql = ", ".join(columns)
    temp_name = "tmp_bronze_batch_payload"
    create_cols = ", ".join(f"{c} text" for c in columns)

    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {temp_name}")
        cur.execute(f"CREATE TEMP TABLE {temp_name} ({create_cols})")

    copy_sql = f"COPY {temp_name} ({col_sql}) FROM STDIN WITH (FORMAT csv, HEADER true)"
    handle = io.StringIO(payload_text(batch))
    with conn.cursor() as cur:
        cur.copy_expert(copy_sql, handle)

    insert_sql = f"""
        INSERT INTO {table} (batch_id, {col_sql})
        SELECT %s, {col_sql} FROM {temp_name}
    """
    with conn.cursor() as cur:
        cur.execute(insert_sql, (batch.batch_id,))
        loaded = cur.rowcount
        cur.execute(f"DROP TABLE IF EXISTS {temp_name}")
    return int(loaded)


def record_ledger(conn, batch: IncomingBatch, *, status: str, notes: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO bronze.ingest_batches (
                batch_id, source_name, event_type, schema_version, checksum,
                row_count, event_time_start, event_time_end, release_seq,
                replay_profile, payload_name, status, ingestion_time, notes
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s::timestamptz, %s
            )
            """,
            (
                batch.batch_id,
                batch.source_name,
                batch.event_type,
                batch.schema_version,
                batch.checksum,
                batch.row_count,
                batch.event_time_start,
                batch.event_time_end,
                batch.release_seq,
                batch.replay_profile,
                (batch.payload_path.name if batch.payload_path else f"{batch.batch_id}.csv"),
                status,
                utc_now(),
                notes,
            ),
        )


def ingest_one(
    conn,
    batch: IncomingBatch,
    *,
    replace: bool,
    dry_run: bool,
) -> dict[str, Any]:
    verified = validate_batch(batch)
    table = verified["table"]
    columns = verified["columns"]
    existing = ledger_lookup(conn, batch.batch_id)

    if existing and not replace:
        if existing["checksum"] != batch.checksum:
            raise SystemExit(
                f"batch_id conflict for {batch.batch_id}: ledger checksum "
                f"{existing['checksum']} != incoming {batch.checksum}. "
                "Pass --replace to overwrite."
            )
        live_count = table_batch_count(conn, table, batch.batch_id)
        return {
            "batch_id": batch.batch_id,
            "action": "skipped",
            "reason": "already_accepted",
            "event_type": batch.event_type,
            "row_count": batch.row_count,
            "live_rows": live_count,
            "checksum": batch.checksum,
        }

    if dry_run:
        return {
            "batch_id": batch.batch_id,
            "action": "would_load",
            "event_type": batch.event_type,
            "row_count": batch.row_count,
            "table": table,
            "replace": bool(existing),
            "checksum": batch.checksum,
        }

    started = time.time()
    if existing and replace:
        deleted = delete_batch_rows(conn, table, batch.batch_id)
        notes = f"replaced prior load ({deleted} rows removed)"
    else:
        notes = "accepted"

    loaded = load_batch_rows(conn, batch, table, columns)
    if loaded != batch.row_count:
        conn.rollback()
        raise SystemExit(
            f"Load row mismatch for {batch.batch_id}: "
            f"expected {batch.row_count}, inserted {loaded}"
        )

    record_ledger(conn, batch, status="accepted", notes=notes)
    conn.commit()
    elapsed = time.time() - started
    return {
        "batch_id": batch.batch_id,
        "action": "replaced" if existing else "loaded",
        "event_type": batch.event_type,
        "row_count": loaded,
        "table": table,
        "seconds": round(elapsed, 2),
        "checksum": batch.checksum,
    }


def summarize_counts(conn) -> dict[str, int]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 'ingest_batches' AS name, count(*)::bigint FROM bronze.ingest_batches
            UNION ALL
            SELECT 'order_events', count(*)::bigint FROM bronze.order_events
            UNION ALL
            SELECT 'shipping_outcomes', count(*)::bigint FROM bronze.shipping_outcomes
            ORDER BY 1
            """
        )
        return {name: int(n) for name, n in cur.fetchall()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--incoming-dir",
        type=Path,
        default=DEFAULT_INCOMING,
        help="Directory with *.csv + *.release.json (default: incoming/clean)",
    )
    parser.add_argument(
        "--batch-id",
        action="append",
        default=[],
        help="Ingest only this batch_id (repeatable). Default with --all is every release.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Ingest every release.json in --incoming-dir",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Delete existing rows for batch_id before reload",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate only; do not write",
    )
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None, help="Override database URL")
    parser.add_argument(
        "--from-replay",
        action="store_true",
        help="Load payloads from replay.batches instead of the incoming folder",
    )
    parser.add_argument(
        "--profile",
        default="anomaly_delay_spike",
        help="Replay profile for --from-replay (default: anomaly_delay_spike)",
    )
    parser.add_argument(
        "--skip-ddl",
        action="store_true",
        help="Do not apply 002_bronze_batch.sql",
    )
    args = parser.parse_args()

    if not args.all and not args.batch_id:
        raise SystemExit("Pass --batch-id <id> and/or --all")
    if args.from_replay and args.all:
        raise SystemExit("--from-replay requires --batch-id")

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
        if not args.skip_ddl and not args.dry_run:
            print("Applying batch Bronze DDL...")
            apply_ddl(conn)
        elif not args.skip_ddl and args.dry_run:
            # Still ensure tables exist so ledger lookups work when possible.
            apply_ddl(conn)

        if args.from_replay:
            selected = [load_replay_batch(conn, args.profile, bid) for bid in args.batch_id]
            print(f"Replay catalog: {args.profile} ({len(selected)} batch(es))")
        else:
            incoming = discover_incoming(args.incoming_dir)
            by_id = {b.batch_id: b for b in incoming}
            if args.all:
                selected = incoming
            else:
                selected = []
                for bid in args.batch_id:
                    if bid not in by_id:
                        known = ", ".join(sorted(by_id)[:8])
                        raise SystemExit(
                            f"batch_id not found in {args.incoming_dir}: {bid}\n"
                            f"Available (sample): {known}"
                        )
                    selected.append(by_id[bid])
            print(f"Incoming: {args.incoming_dir} ({len(selected)} batch(es))")

        for batch in selected:
            print(f"\n→ {batch.batch_id} ({batch.event_type}, {batch.row_count} rows)")
            result = ingest_one(
                conn,
                batch,
                replace=args.replace,
                dry_run=args.dry_run,
            )
            results.append(result)
            print(f"  action={result['action']}  {json.dumps({k: v for k, v in result.items() if k != 'action'})}")

        counts = summarize_counts(conn)
        print("\nBronze batch counts:")
        for name in ("ingest_batches", "order_events", "shipping_outcomes"):
            print(f"  {name}: {counts.get(name, 0):,}")
    finally:
        conn.close()

    loaded = sum(1 for r in results if r["action"] in {"loaded", "replaced"})
    skipped = sum(1 for r in results if r["action"] == "skipped")
    print(f"\nDone: {loaded} loaded/replaced, {skipped} skipped, {len(results)} total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
