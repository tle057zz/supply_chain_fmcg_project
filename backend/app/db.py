"""Day 6 — Warehouse connection for the API.

Reads ``pipelines/ingestion/.db_env`` (External Database URL) and sets
``sslmode=require`` unless the URL already sets ``sslmode``. Pass ``--dsn``
to point a test at another database.

Examples:
  python3 -m backend.app.db
  python3 -m backend.app.db --dsn postgresql://runner@localhost/postgres?sslmode=disable
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"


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


def resolve_dsn(env: dict[str, str], dsn_override: str | None = None) -> str:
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


class WarehouseUnavailable(Exception):
    """The API could not open a connection to the warehouse."""


def connect(dsn: str):
    return psycopg2.connect(dsn, connect_timeout=8)


def load_dsn(env_file: Path = DEFAULT_ENV, dsn_override: str | None = None) -> str:
    try:
        env = {} if dsn_override else parse_db_env(env_file)
        return resolve_dsn(env, dsn_override)
    except SystemExit as exc:
        raise WarehouseUnavailable(str(exc)) from exc


def fetch_snapshot_at(
    env_file: Path = DEFAULT_ENV, dsn_override: str | None = None
) -> datetime | None:
    """Return gold.current_snapshot.snapshot_at, or None when Gold is unpublished."""
    dsn = load_dsn(env_file, dsn_override)
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT snapshot_at FROM gold.current_snapshot")
            row = cur.fetchone()
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    except psycopg2.Error:
        return None
    finally:
        conn.close()
    if row is None or row[0] is None:
        return None
    value = row[0]
    if not isinstance(value, datetime):
        raise WarehouseUnavailable("gold.current_snapshot.snapshot_at is not a timestamp.")
    return value


def check_connection(dsn: str) -> None:
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            row = cur.fetchone()
        if row is None or row[0] != 1:
            raise SystemExit("Database check failed: SELECT 1 did not return 1.")
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV,
        help="Render credential dump (default: pipelines/ingestion/.db_env)",
    )
    parser.add_argument(
        "--dsn",
        default=None,
        help="Override database URL (otherwise External Database URL from --env-file)",
    )
    args = parser.parse_args(argv)
    env = {} if args.dsn else parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    print(f"Connecting to {redacted_host(dsn)}")
    check_connection(dsn)
    print("database ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
