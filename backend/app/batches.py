"""Read the Silver publish ledger. Accepted rows stay in Silver; quarantined rows are the rejections."""

from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2.errors import UndefinedTable
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn


class LedgerNotPublished(Exception):
    """Silver or Bronze batch ledger tables are not in the warehouse yet."""


TOTALS_SQL = """
SELECT
    count(*)::bigint AS total,
    coalesce(sum(row_count), 0)::bigint AS received_total,
    coalesce(
        sum(coalesce(accepted_count, row_count - coalesce(quarantined_count, 0))),
        0
    )::bigint AS accepted_total,
    coalesce(sum(coalesce(quarantined_count, 0)), 0)::bigint AS quarantined_total
FROM silver.publish_batches
"""

PAGE_SQL = """
SELECT
    s.batch_id,
    s.event_type,
    b.release_seq,
    s.row_count AS received_count,
    coalesce(s.accepted_count, s.row_count - coalesce(s.quarantined_count, 0))
        AS accepted_count,
    coalesce(s.quarantined_count, 0) AS quarantined_count,
    b.status AS bronze_status,
    s.published_at
FROM silver.publish_batches s
LEFT JOIN bronze.ingest_batches b ON b.batch_id = s.batch_id
ORDER BY b.release_seq DESC NULLS LAST, s.published_at DESC, s.batch_id DESC
LIMIT %s OFFSET %s
"""


def _row(row: dict[str, Any]) -> dict[str, Any]:
    release_seq = row["release_seq"]
    return {
        "batch_id": row["batch_id"],
        "event_type": row["event_type"],
        "release_seq": None if release_seq is None else int(release_seq),
        "received_count": int(row["received_count"]),
        "accepted_count": int(row["accepted_count"]),
        "quarantined_count": int(row["quarantined_count"]),
        "bronze_status": row["bronze_status"],
        "published_at": row["published_at"],
    }


def fetch_batches(*, limit: int, offset: int) -> dict[str, Any]:
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(TOTALS_SQL)
                totals = cur.fetchone()
                cur.execute(PAGE_SQL, (limit, offset))
                batches = [_row(dict(row)) for row in cur.fetchall()]
            except UndefinedTable as exc:
                raise LedgerNotPublished() from exc
            except psycopg2.OperationalError as exc:
                raise WarehouseUnavailable(str(exc)) from exc
    finally:
        conn.close()
    return {
        "total": int(totals["total"]),
        "received_total": int(totals["received_total"]),
        "accepted_total": int(totals["accepted_total"]),
        "quarantined_total": int(totals["quarantined_total"]),
        "limit": limit,
        "offset": offset,
        "batches": batches,
    }
