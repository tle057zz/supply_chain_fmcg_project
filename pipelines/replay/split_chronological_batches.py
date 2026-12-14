#!/usr/bin/env python3
"""Day 2.1 — Split Bronze transactions into chronological ~1k-row batches.

Reads `bronze.order_items` from Render Postgres (credentials in
`pipelines/ingestion/.db_env`), sorts by `order_date` / `order_item_id`,
and writes batch CSV payloads + sidecar metadata under `data/batches/clean/`.

Does not modify Bronze tables or `data/original/`.
Does not yet split order vs shipping-outcome events (Day 2.2) or inject
anomaly profiles (Day 2.4). Batches use interim event_type=`transaction`.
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
from typing import Any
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
ORDER_ITEM_ID_COL = "order_item_id"
SOURCE_NAME = "transactions"
EVENT_TYPE = "transaction"
SCHEMA_VERSION = "bronze_order_items_v1"
REPLAY_PROFILE = "clean"
DEFAULT_BATCH_SIZE = 1000
PAYLOAD_ENCODING = "utf-8"
BRONZE_TABLE = "bronze.order_items"
EXPECTED_ORDER_ITEMS = 180_519
DEFAULT_ENV = Path(__file__).resolve().parents[1] / "ingestion" / ".db_env"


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
    notes: str = (
        "Day 2.1 chronological slice from Render bronze.order_items; "
        "order/outcome split deferred to Day 2.2"
    )


ORDER_BY_SQL = f"""
ORDER BY to_timestamp({ORDER_DATE_COL}, 'MM/DD/YYYY HH24:MI') NULLS LAST,
         NULLIF({ORDER_ITEM_ID_COL}, '')::bigint NULLS LAST
"""


def load_sorted_rows_from_bronze(
    dsn: str,
    *,
    limit: int | None,
) -> tuple[list[str], list[dict[str, str]], list[datetime], int]:
    print(f"Connecting to {redacted_target(dsn)} ...")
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

            sql = f"SELECT * FROM {BRONZE_TABLE} {ORDER_BY_SQL}"
            params: tuple[Any, ...] = ()
            if limit is not None:
                sql += " LIMIT %s"
                params = (limit,)
                print(f"  fetching first {limit:,} chronological rows ...")
            else:
                print(f"  fetching all {bronze_count:,} rows (ordered) ...")

            cur.execute(sql, params)
            raw_rows = list(cur.fetchall())
    finally:
        conn.close()

    if not raw_rows:
        raise SystemExit(f"No rows in {BRONZE_TABLE}.")

    fieldnames = list(raw_rows[0].keys())
    if ORDER_DATE_COL not in fieldnames:
        raise SystemExit(f"Missing required column: {ORDER_DATE_COL}")
    if ORDER_ITEM_ID_COL not in fieldnames:
        raise SystemExit(f"Missing required column: {ORDER_ITEM_ID_COL}")

    rows: list[dict[str, str]] = []
    parse_fail = 0
    event_times: list[datetime] = []
    for raw in raw_rows:
        row = {k: cell_str(v) for k, v in raw.items()}
        order_dt = try_parse_date(row.get(ORDER_DATE_COL, ""))
        if order_dt is None:
            parse_fail += 1
            continue
        rows.append(row)
        event_times.append(order_dt)

    if parse_fail:
        print(
            f"warning: skipped {parse_fail} rows with unparseable {ORDER_DATE_COL}",
            file=sys.stderr,
        )

    return fieldnames, rows, event_times, bronze_count


def write_batch_csv(
    path: Path,
    fieldnames: list[str],
    rows: list[dict[str, str]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=PAYLOAD_ENCODING, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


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


def build_batches(
    fieldnames: list[str],
    rows: list[dict[str, str]],
    event_times: list[datetime],
    *,
    out_dir: Path,
    batch_size: int,
) -> list[BatchMeta]:
    payload_dir = out_dir / "batches"
    payload_dir.mkdir(parents=True, exist_ok=True)

    metas: list[BatchMeta] = []
    predecessor: str | None = None

    for seq, (start, end) in enumerate(chunk_indices(len(rows), batch_size), start=1):
        chunk = rows[start:end]
        times = event_times[start:end]
        t_start = times[0]
        t_end = times[-1]
        date_token = t_start.strftime("%Y-%m-%d")
        batch_id = f"{SOURCE_NAME}_{EVENT_TYPE}_{date_token}_{seq:04d}"
        payload_name = f"{batch_id}.csv"
        payload_path = payload_dir / payload_name

        write_batch_csv(payload_path, fieldnames, chunk)
        checksum = sha256_file(payload_path)

        meta = BatchMeta(
            batch_id=batch_id,
            source_name=SOURCE_NAME,
            event_type=EVENT_TYPE,
            schema_version=SCHEMA_VERSION,
            checksum=checksum,
            row_count=len(chunk),
            event_time_start=iso_naive(t_start),
            event_time_end=iso_naive(t_end),
            ingestion_time=None,
            replay_profile=REPLAY_PROFILE,
            sequence=seq,
            payload_file=f"batches/{payload_name}",
            predecessor_batch_id=predecessor,
        )
        sidecar = payload_dir / f"{batch_id}.json"
        sidecar.write_text(
            json.dumps(asdict(meta), indent=2, sort_keys=False) + "\n",
            encoding="utf-8",
        )
        metas.append(meta)
        predecessor = batch_id

    return metas


def write_manifest(
    path: Path,
    *,
    source_label: str,
    bronze_count: int,
    batch_size: int,
    limit: int | None,
    metas: list[BatchMeta],
) -> dict[str, Any]:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest: dict[str, Any] = {
        "generated_at": generated_at,
        "day2_task": "1_chronological_split",
        "source": source_label,
        "source_table": BRONZE_TABLE,
        "bronze_row_count": bronze_count,
        "payload_encoding": PAYLOAD_ENCODING,
        "sort_keys": [ORDER_DATE_COL, ORDER_ITEM_ID_COL],
        "batch_size_target": batch_size,
        "row_limit": limit,
        "replay_profile": REPLAY_PROFILE,
        "event_type": EVENT_TYPE,
        "notes": (
            "Full bronze.order_items rows sorted by order_date from Render. "
            "Order vs shipping-outcome separation is Day 2.2."
        ),
        "batch_count": len(metas),
        "total_rows": sum(m.row_count for m in metas),
        "first_batch_id": metas[0].batch_id if metas else None,
        "last_batch_id": metas[-1].batch_id if metas else None,
        "event_time_start": metas[0].event_time_start if metas else None,
        "event_time_end": metas[-1].event_time_end if metas else None,
        "batches": [asdict(m) for m in metas],
    }
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description=(
            "Day 2.1: split Render bronze.order_items into chronological "
            "~1k-row batches."
        )
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV,
        help="Render env dump (default: pipelines/ingestion/.db_env).",
    )
    parser.add_argument(
        "--dsn",
        default=None,
        help="Override Postgres URL (otherwise from --env-file).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=root / "data" / "batches" / "clean",
        help="Output directory for batches + manifest (default: data/batches/clean).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Target rows per batch (default: {DEFAULT_BATCH_SIZE}).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max rows after chronological sort (smoke tests).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow writing into a non-empty out-dir (overwrites matching files).",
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

    env = parse_db_env(args.env_file) if args.dsn is None else {}
    dsn = resolve_dsn(env, args.dsn)
    source_label = f"{BRONZE_TABLE} @ {redacted_target(dsn)}"

    fieldnames, rows, event_times, bronze_count = load_sorted_rows_from_bronze(
        dsn, limit=args.limit
    )
    if not rows:
        raise SystemExit("No rows to batch.")

    print(
        f"Sorted {len(rows):,} rows by {ORDER_DATE_COL} "
        f"({iso_naive(event_times[0])} → {iso_naive(event_times[-1])})"
    )
    print(f"Writing batches (size={args.batch_size}) → {out_dir}")

    metas = build_batches(
        fieldnames,
        rows,
        event_times,
        out_dir=out_dir,
        batch_size=args.batch_size,
    )
    manifest_path = out_dir / "manifest.json"
    manifest = write_manifest(
        manifest_path,
        source_label=source_label,
        bronze_count=bronze_count,
        batch_size=args.batch_size,
        limit=args.limit,
        metas=metas,
    )

    print()
    print(f"source:       {source_label}")
    print(f"batch_count:  {manifest['batch_count']}")
    print(f"total_rows:   {manifest['total_rows']:,}")
    print(f"first_batch:  {manifest['first_batch_id']}")
    print(f"last_batch:   {manifest['last_batch_id']}")
    print(f"manifest:     {manifest_path}")
    print()
    print("Done. Bronze tables and data/original/ were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
