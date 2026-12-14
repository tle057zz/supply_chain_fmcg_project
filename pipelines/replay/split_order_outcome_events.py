#!/usr/bin/env python3
"""Day 2.2 — Split transaction rows into order vs shipping-outcome events.

Default input: Day 2.1 batches under `data/batches/clean/` (from Render Bronze).
Optional: `--from-render` to read `bronze.order_items` directly.

Writes under `data/batches/events/clean/`:
  - order batches (~1k rows) timed by order_date
  - shipping_outcome batches (~1k rows) timed by shipping_date
  - manifest.json
  - release_schedule.json (batches interleaved by event time for replay)

Order payloads omit future outcome fields so replay cannot leak late/delivery
labels at order creation time.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import RealDictCursor

DATE_FMTS = (
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)

ORDER_DATE_COL = "order_date"
SHIPPING_DATE_COL = "shipping_date"
ORDER_ITEM_ID_COL = "order_item_id"
ORDER_ID_COL = "order_id"

SOURCE_NAME = "transactions"
REPLAY_PROFILE = "clean"
DEFAULT_BATCH_SIZE = 1000
PAYLOAD_ENCODING = "utf-8"
BRONZE_TABLE = "bronze.order_items"
EXPECTED_ORDER_ITEMS = 180_519
DEFAULT_ENV = Path(__file__).resolve().parents[1] / "ingestion" / ".db_env"

# Fields that must not appear on order events (future / observed outcomes).
OUTCOME_ONLY_FIELDS = (
    "shipping_date",
    "days_for_shipping_real",
    "delivery_status",
    "late_delivery_risk",
)

# Natural keys + observed shipping fields for outcome events.
OUTCOME_FIELDS = (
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

SCHEMA_ORDER = "bronze_order_event_v0"
SCHEMA_OUTCOME = "bronze_shipping_outcome_event_v0"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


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


def redacted_target(dsn: str) -> str:
    parsed = urlparse(dsn)
    host = parsed.hostname or "?"
    db = (parsed.path or "/").lstrip("/") or "?"
    return f"{host}/{db}"


def try_parse_date(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in DATE_FMTS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def iso_naive(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def cell_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def item_id_key(raw: str) -> tuple[int, str]:
    text = (raw or "").strip()
    try:
        return (int(text), text)
    except ValueError:
        return (-1, text)


@dataclass
class BatchMeta:
    batch_id: str
    source_name: str
    event_type: str
    schema_version: str
    checksum: str
    row_count: int
    event_time_start: str
    event_time_end: str
    ingestion_time: str | None
    replay_profile: str
    sequence: int
    payload_file: str
    predecessor_batch_id: str | None = None
    notes: str = "Day 2.2 order/outcome event split"


def chunk_indices(n_rows: int, batch_size: int) -> list[tuple[int, int]]:
    if batch_size < 1:
        raise SystemExit("--batch-size must be >= 1")
    ranges: list[tuple[int, int]] = []
    start = 0
    while start < n_rows:
        end = min(start + batch_size, n_rows)
        ranges.append((start, end))
        start = end
    return ranges


def write_batch_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=PAYLOAD_ENCODING, newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            lineterminator="\n",
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)


def load_rows_from_day21(in_dir: Path, *, limit: int | None) -> tuple[list[str], list[dict[str, str]]]:
    manifest_path = in_dir / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(
            f"Missing Day 2.1 manifest: {manifest_path}\n"
            "Run ./pipelines/replay/run_split_batches.sh first, or pass --from-render."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    batch_entries = manifest.get("batches") or []
    if not batch_entries:
        raise SystemExit(f"No batches listed in {manifest_path}")

    fieldnames: list[str] | None = None
    rows: list[dict[str, str]] = []
    for entry in batch_entries:
        rel = entry.get("payload_file")
        if not rel:
            continue
        path = in_dir / rel
        with path.open("r", encoding=PAYLOAD_ENCODING, newline="") as handle:
            reader = csv.DictReader(handle)
            if fieldnames is None:
                fieldnames = list(reader.fieldnames or [])
            for row in reader:
                rows.append({k: cell_str(v) for k, v in row.items()})
                if limit is not None and len(rows) >= limit:
                    return fieldnames, rows

    if not fieldnames:
        raise SystemExit("No columns found in Day 2.1 batch CSVs.")
    return fieldnames, rows


def load_rows_from_render(
    dsn: str,
    *,
    limit: int | None,
) -> tuple[list[str], list[dict[str, str]], str]:
    print(f"Connecting to {redacted_target(dsn)} ...")
    order_by = f"""
        ORDER BY to_timestamp({ORDER_DATE_COL}, 'MM/DD/YYYY HH24:MI') NULLS LAST,
                 NULLIF({ORDER_ITEM_ID_COL}, '')::bigint NULLS LAST
    """
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"SELECT count(*)::bigint AS n FROM {BRONZE_TABLE}")
            bronze_count = int(cur.fetchone()["n"])
            print(f"  {BRONZE_TABLE} row count: {bronze_count:,}")
            if bronze_count != EXPECTED_ORDER_ITEMS:
                print(
                    f"warning: expected {EXPECTED_ORDER_ITEMS:,} rows, "
                    f"found {bronze_count:,}",
                    file=sys.stderr,
                )
            sql = f"SELECT * FROM {BRONZE_TABLE} {order_by}"
            params: tuple[Any, ...] = ()
            if limit is not None:
                sql += " LIMIT %s"
                params = (limit,)
            cur.execute(sql, params)
            raw_rows = list(cur.fetchall())
    finally:
        conn.close()

    if not raw_rows:
        raise SystemExit(f"No rows in {BRONZE_TABLE}.")
    fieldnames = list(raw_rows[0].keys())
    rows = [{k: cell_str(v) for k, v in raw.items()} for raw in raw_rows]
    source_label = f"{BRONZE_TABLE} @ {redacted_target(dsn)}"
    return fieldnames, rows, source_label


def project_order_row(row: dict[str, str], order_fields: list[str]) -> dict[str, str]:
    return {k: row.get(k, "") for k in order_fields}


def project_outcome_row(row: dict[str, str]) -> dict[str, str]:
    return {k: row.get(k, "") for k in OUTCOME_FIELDS}


def build_order_fields(all_fields: list[str]) -> list[str]:
    blocked = set(OUTCOME_ONLY_FIELDS)
    order_fields = [c for c in all_fields if c not in blocked]
    missing_required = [
        c for c in (ORDER_ITEM_ID_COL, ORDER_ID_COL, ORDER_DATE_COL) if c not in order_fields
    ]
    if missing_required:
        raise SystemExit(f"Source missing required order columns: {missing_required}")
    for col in OUTCOME_ONLY_FIELDS:
        if col in order_fields:
            raise SystemExit(f"Internal error: outcome field left on order schema: {col}")
    return order_fields


def split_events(
    rows: Iterable[dict[str, str]],
    order_fields: list[str],
) -> tuple[list[tuple[datetime, dict[str, str]]], list[tuple[datetime, dict[str, str]]], dict[str, int]]:
    orders: list[tuple[datetime, dict[str, str]]] = []
    outcomes: list[tuple[datetime, dict[str, str]]] = []
    stats = {
        "source_rows": 0,
        "orders": 0,
        "outcomes": 0,
        "skipped_bad_order_date": 0,
        "skipped_bad_shipping_date": 0,
        "shipping_before_order": 0,
    }

    for row in rows:
        stats["source_rows"] += 1
        order_dt = try_parse_date(row.get(ORDER_DATE_COL, ""))
        if order_dt is None:
            stats["skipped_bad_order_date"] += 1
            continue
        orders.append((order_dt, project_order_row(row, order_fields)))
        stats["orders"] += 1

        ship_dt = try_parse_date(row.get(SHIPPING_DATE_COL, ""))
        if ship_dt is None:
            stats["skipped_bad_shipping_date"] += 1
            continue
        if ship_dt < order_dt:
            stats["shipping_before_order"] += 1
        outcomes.append((ship_dt, project_outcome_row(row)))
        stats["outcomes"] += 1

    def sort_key(item: tuple[datetime, dict[str, str]]) -> tuple[datetime, int, str]:
        dt, row = item
        iid_num, iid_raw = item_id_key(row.get(ORDER_ITEM_ID_COL, ""))
        return (dt, iid_num, iid_raw)

    orders.sort(key=sort_key)
    outcomes.sort(key=sort_key)
    return orders, outcomes, stats


def emit_batches(
    events: list[tuple[datetime, dict[str, str]]],
    *,
    event_type: str,
    schema_version: str,
    fieldnames: list[str],
    out_dir: Path,
    batch_size: int,
) -> list[BatchMeta]:
    payload_dir = out_dir / "batches"
    payload_dir.mkdir(parents=True, exist_ok=True)
    metas: list[BatchMeta] = []
    predecessor: str | None = None

    for seq, (start, end) in enumerate(chunk_indices(len(events), batch_size), start=1):
        chunk = events[start:end]
        times = [t for t, _ in chunk]
        rows = [r for _, r in chunk]
        t_start, t_end = times[0], times[-1]
        date_token = t_start.strftime("%Y-%m-%d")
        batch_id = f"{SOURCE_NAME}_{event_type}_{date_token}_{seq:04d}"
        payload_name = f"{batch_id}.csv"
        payload_path = payload_dir / payload_name
        write_batch_csv(payload_path, fieldnames, rows)
        meta = BatchMeta(
            batch_id=batch_id,
            source_name=SOURCE_NAME,
            event_type=event_type,
            schema_version=schema_version,
            checksum=sha256_file(payload_path),
            row_count=len(rows),
            event_time_start=iso_naive(t_start),
            event_time_end=iso_naive(t_end),
            ingestion_time=None,
            replay_profile=REPLAY_PROFILE,
            sequence=seq,
            payload_file=f"batches/{payload_name}",
            predecessor_batch_id=predecessor,
            notes=(
                "Order event batch; outcome fields excluded"
                if event_type == "order"
                else "Shipping outcome batch; timed by shipping_date"
            ),
        )
        (payload_dir / f"{batch_id}.json").write_text(
            json.dumps(asdict(meta), indent=2) + "\n",
            encoding="utf-8",
        )
        metas.append(meta)
        predecessor = batch_id

    return metas


def build_release_schedule(order_metas: list[BatchMeta], outcome_metas: list[BatchMeta]) -> list[dict[str, Any]]:
    """Interleave batches by event_time_start; orders before outcomes on ties."""

    def key(meta: BatchMeta) -> tuple[datetime, int, int]:
        start = try_parse_date(meta.event_time_start.replace("T", " "))
        assert start is not None
        type_rank = 0 if meta.event_type == "order" else 1
        return (start, type_rank, meta.sequence)

    combined = sorted([*order_metas, *outcome_metas], key=key)
    schedule: list[dict[str, Any]] = []
    watermark: str | None = None
    for i, meta in enumerate(combined, start=1):
        watermark = meta.event_time_end
        schedule.append(
            {
                "release_seq": i,
                "batch_id": meta.batch_id,
                "event_type": meta.event_type,
                "event_time_start": meta.event_time_start,
                "event_time_end": meta.event_time_end,
                "row_count": meta.row_count,
                "payload_file": meta.payload_file,
                "watermark_after": watermark,
            }
        )
    return schedule


def assert_no_order_leakage(order_metas: list[BatchMeta], out_dir: Path) -> None:
    for meta in order_metas:
        path = out_dir / meta.payload_file
        with path.open("r", encoding=PAYLOAD_ENCODING, newline="") as handle:
            reader = csv.DictReader(handle)
            cols = set(reader.fieldnames or [])
        leaked = sorted(cols.intersection(OUTCOME_ONLY_FIELDS))
        if leaked:
            raise SystemExit(f"Leakage in {meta.batch_id}: columns {leaked}")


def write_outputs(
    out_dir: Path,
    *,
    source_label: str,
    stats: dict[str, int],
    order_fields: list[str],
    order_metas: list[BatchMeta],
    outcome_metas: list[BatchMeta],
    batch_size: int,
    limit: int | None,
) -> dict[str, Any]:
    schedule = build_release_schedule(order_metas, outcome_metas)
    assert_no_order_leakage(order_metas, out_dir)

    all_metas = [*order_metas, *outcome_metas]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = {
        "generated_at": generated_at,
        "day2_task": "2_order_outcome_split",
        "source": source_label,
        "payload_encoding": PAYLOAD_ENCODING,
        "batch_size_target": batch_size,
        "row_limit": limit,
        "replay_profile": REPLAY_PROFILE,
        "order_schema_version": SCHEMA_ORDER,
        "outcome_schema_version": SCHEMA_OUTCOME,
        "order_fields": order_fields,
        "outcome_fields": list(OUTCOME_FIELDS),
        "outcome_only_fields_excluded_from_orders": list(OUTCOME_ONLY_FIELDS),
        "stats": stats,
        "order_batch_count": len(order_metas),
        "outcome_batch_count": len(outcome_metas),
        "batch_count": len(all_metas),
        "total_event_rows": sum(m.row_count for m in all_metas),
        "first_order_batch_id": order_metas[0].batch_id if order_metas else None,
        "last_order_batch_id": order_metas[-1].batch_id if order_metas else None,
        "first_outcome_batch_id": outcome_metas[0].batch_id if outcome_metas else None,
        "last_outcome_batch_id": outcome_metas[-1].batch_id if outcome_metas else None,
        "release_steps": len(schedule),
        "notes": (
            "Orders omit shipping_date / real ship days / delivery_status / "
            "late_delivery_risk. Use release_schedule.json for watermarked replay."
        ),
        "batches": [asdict(m) for m in all_metas],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "release_schedule.json").write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "day2_task": "2_order_outcome_split",
                "rule": (
                    "Release in release_seq order. Advance simulation watermark to "
                    "watermark_after after each accepted batch. Order batches never "
                    "carry outcome-only fields."
                ),
                "steps": schedule,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Day 2.2: split transactions into order and shipping-outcome batches."
    )
    parser.add_argument(
        "--in-dir",
        type=Path,
        default=root / "data" / "batches" / "clean",
        help="Day 2.1 batch dir (default: data/batches/clean).",
    )
    parser.add_argument(
        "--from-render",
        action="store_true",
        help="Read bronze.order_items from Render instead of Day 2.1 batches.",
    )
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=root / "data" / "batches" / "events" / "clean",
        help="Output dir (default: data/batches/events/clean).",
    )
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max source transaction rows (smoke tests).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow writing into a non-empty out-dir.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out_dir: Path = args.out_dir

    if out_dir.exists():
        existing = list(out_dir.rglob("*"))
        if existing and not args.force:
            raise SystemExit(
                f"Out dir is not empty: {out_dir}\n"
                "Re-run with --force to overwrite, or choose a new --out-dir."
            )
    else:
        out_dir.mkdir(parents=True, exist_ok=True)

    if args.from_render:
        env = parse_db_env(args.env_file) if args.dsn is None else {}
        dsn = resolve_dsn(env, args.dsn)
        fieldnames, rows, source_label = load_rows_from_render(dsn, limit=args.limit)
    else:
        print(f"Reading Day 2.1 batches from {args.in_dir} ...")
        fieldnames, rows = load_rows_from_day21(args.in_dir, limit=args.limit)
        source_label = f"day2.1_batches:{args.in_dir}"

    order_fields = build_order_fields(fieldnames)
    print(f"Source rows: {len(rows):,}")
    print(f"Order columns: {len(order_fields)} (excluded {list(OUTCOME_ONLY_FIELDS)})")
    print(f"Outcome columns: {len(OUTCOME_FIELDS)}")

    orders, outcomes, stats = split_events(rows, order_fields)
    for key in (
        "skipped_bad_order_date",
        "skipped_bad_shipping_date",
        "shipping_before_order",
    ):
        if stats[key]:
            print(f"warning: {key}={stats[key]:,}", file=sys.stderr)

    if not orders:
        raise SystemExit("No order events produced.")
    if not outcomes:
        raise SystemExit("No shipping-outcome events produced.")

    print(
        f"Orders: {len(orders):,} "
        f"({iso_naive(orders[0][0])} → {iso_naive(orders[-1][0])})"
    )
    print(
        f"Outcomes: {len(outcomes):,} "
        f"({iso_naive(outcomes[0][0])} → {iso_naive(outcomes[-1][0])})"
    )
    print(f"Writing event batches (size={args.batch_size}) → {out_dir}")

    order_metas = emit_batches(
        orders,
        event_type="order",
        schema_version=SCHEMA_ORDER,
        fieldnames=order_fields,
        out_dir=out_dir,
        batch_size=args.batch_size,
    )
    outcome_metas = emit_batches(
        outcomes,
        event_type="shipping_outcome",
        schema_version=SCHEMA_OUTCOME,
        fieldnames=list(OUTCOME_FIELDS),
        out_dir=out_dir,
        batch_size=args.batch_size,
    )
    manifest = write_outputs(
        out_dir,
        source_label=source_label,
        stats=stats,
        order_fields=order_fields,
        order_metas=order_metas,
        outcome_metas=outcome_metas,
        batch_size=args.batch_size,
        limit=args.limit,
    )

    print()
    print(f"source:            {source_label}")
    print(f"order_batches:     {manifest['order_batch_count']}")
    print(f"outcome_batches:   {manifest['outcome_batch_count']}")
    print(f"release_steps:     {manifest['release_steps']}")
    print(f"total_event_rows:  {manifest['total_event_rows']:,}")
    print(f"first_order:       {manifest['first_order_batch_id']}")
    print(f"first_outcome:     {manifest['first_outcome_batch_id']}")
    print(f"manifest:          {out_dir / 'manifest.json'}")
    print(f"release_schedule:  {out_dir / 'release_schedule.json'}")
    print()
    print("Done. No leakage fields on order batches. Source data unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
