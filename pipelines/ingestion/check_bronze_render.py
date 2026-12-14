#!/usr/bin/env python3
"""Connect to Render Postgres and sample SELECT * from Bronze tables.

Usage:
  python3 pipelines/ingestion/check_bronze_render.py
  python3 pipelines/ingestion/check_bronze_render.py --limit 5

Reads pipelines/ingestion/.db_env (do not commit that file).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import RealDictCursor

DEFAULT_ENV = Path(__file__).resolve().parent / ".db_env"


def parse_db_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"Missing env file: {path}")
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
        raise SystemExit("No External Database URL found in .db_env (or pass --dsn).")
    parsed = urlparse(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")
    return urlunparse(parsed._replace(query=urlencode(query)))


def print_rows(title: str, rows: list[dict]) -> None:
    print(f"\n=== {title} ({len(rows)} row(s)) ===")
    if not rows:
        print("(no rows)")
        return
    print(json.dumps(rows, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None, help="Override database URL")
    parser.add_argument(
        "--limit",
        type=int,
        default=3,
        help="Rows per SELECT * (default: 3; avoid dumping full tables)",
    )
    args = parser.parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be >= 1")

    env = parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    host = urlparse(dsn).hostname or "?"
    db = (urlparse(dsn).path or "/").lstrip("/") or "?"

    print(f"Connecting to {host}/{db} ...")
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT current_database() AS database, current_user AS user")
            print("Connected:", dict(cur.fetchone()))

            cur.execute(
                """
                SELECT 'order_items' AS table_name, count(*)::bigint AS n FROM bronze.order_items
                UNION ALL
                SELECT 'access_logs', count(*)::bigint FROM bronze.access_logs
                UNION ALL
                SELECT 'data_dictionary', count(*)::bigint FROM bronze.data_dictionary
                ORDER BY 1
                """
            )
            print("\n=== counts ===")
            for row in cur.fetchall():
                print(f"  {row['table_name']}: {row['n']:,}")

            cur.execute("SELECT * FROM bronze.order_items LIMIT %s", (args.limit,))
            print_rows("SELECT * FROM bronze.order_items", list(cur.fetchall()))

            cur.execute("SELECT * FROM bronze.access_logs LIMIT %s", (args.limit,))
            print_rows("SELECT * FROM bronze.access_logs", list(cur.fetchall()))

            cur.execute("SELECT * FROM bronze.data_dictionary LIMIT %s", (args.limit,))
            print_rows("SELECT * FROM bronze.data_dictionary", list(cur.fetchall()))

            cur.execute(
                "SELECT count(DISTINCT order_id)::bigint AS distinct_orders FROM bronze.order_items"
            )
            print("\n=== grain check ===")
            print(dict(cur.fetchone()))
    finally:
        conn.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
