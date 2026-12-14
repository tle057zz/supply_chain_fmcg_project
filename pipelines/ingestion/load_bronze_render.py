#!/usr/bin/env python3
"""Load data/original CSVs into Render Postgres Bronze tables.

Reads connection settings from pipelines/ingestion/.db_env (never commit that file).
Uses the External Database URL so the load can run from a laptop.

Source CSVs under data/original/ are read only.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV = Path(__file__).resolve().parent / ".db_env"
DDL_PATH = Path(__file__).resolve().parent / "001_bronze_raw.sql"
DATA_DIR = ROOT / "data" / "original"

EXPECTED_COUNTS = {
    "order_items": 180_519,
    "access_logs": 469_977,
    "data_dictionary": 52,
}

LOADS = (
    {
        "table": "bronze.order_items",
        "file": DATA_DIR / "DataCoSupplyChainDataset.csv",
        "encoding": "latin-1",
        "count_key": "order_items",
    },
    {
        "table": "bronze.access_logs",
        "file": DATA_DIR / "tokenized_access_logs.csv",
        "encoding": "utf-8",
        "count_key": "access_logs",
    },
    {
        "table": "bronze.data_dictionary",
        "file": DATA_DIR / "DescriptionDataCoSupplyChain.csv",
        "encoding": "utf-8",
        "count_key": "data_dictionary",
    },
)


def parse_db_env(path: Path) -> dict[str, str]:
    """Parse Render-style 'Label: value' env dump into a dict."""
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
    if dsn_override:
        dsn = dsn_override
    else:
        dsn = env.get("external database url") or env.get("database url")
        if not dsn:
            raise SystemExit(
                "No External Database URL found in .db_env. "
                "Add 'External Database URL: postgresql://...' or pass --dsn."
            )

    # Render requires TLS from external clients.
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
    ddl = DDL_PATH.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(ddl)
    conn.commit()


def copy_csv(conn, table: str, path: Path, encoding: str) -> int:
    if not path.exists():
        raise SystemExit(f"Missing source CSV: {path}")

    sql = f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER true)"
    started = time.time()
    with path.open("r", encoding=encoding, newline="") as handle:
        with conn.cursor() as cur:
            cur.copy_expert(sql, handle)
            # rowcount is set for COPY in psycopg2
            loaded = cur.rowcount
    conn.commit()
    elapsed = time.time() - started
    print(f"  loaded {table}: {loaded:,} rows from {path.name} in {elapsed:.1f}s")
    return loaded


def table_counts(conn) -> dict[str, int]:
    sql = """
        SELECT 'order_items' AS table_name, count(*)::bigint AS n FROM bronze.order_items
        UNION ALL
        SELECT 'access_logs', count(*)::bigint FROM bronze.access_logs
        UNION ALL
        SELECT 'data_dictionary', count(*)::bigint FROM bronze.data_dictionary
        ORDER BY 1
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return {name: int(n) for name, n in cur.fetchall()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV,
        help="Path to Render credential dump (default: pipelines/ingestion/.db_env)",
    )
    parser.add_argument(
        "--dsn",
        default=None,
        help="Override database URL (otherwise External Database URL from --env-file)",
    )
    parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="Do not fail when row counts differ from the Day 1 source profile",
    )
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
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, version()")
            db, user, version = cur.fetchone()
            print(f"Connected as {user} to {db}")
            print(f"Server: {version.split(',')[0]}")

        print("Applying Bronze DDL...")
        apply_ddl(conn)

        print("Loading CSVs (source files unchanged)...")
        for item in LOADS:
            copy_csv(conn, item["table"], item["file"], item["encoding"])

        counts = table_counts(conn)
        print("Bronze counts:")
        ok = True
        for name in ("access_logs", "data_dictionary", "order_items"):
            actual = counts[name]
            expected = EXPECTED_COUNTS[name]
            mark = "OK" if actual == expected else "MISMATCH"
            if actual != expected:
                ok = False
            print(f"  {name}: {actual:,} (expected {expected:,}) [{mark}]")

        if not ok and not args.skip_verify:
            return 1
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
