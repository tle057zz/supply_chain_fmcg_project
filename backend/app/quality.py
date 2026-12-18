"""Read silver.quarantine. The row payload stays out of the list response."""

from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.app.db import WarehouseUnavailable, connect, load_dsn

COLUMNS = """
    quarantine_id,
    batch_id,
    event_type,
    reason_codes,
    order_item_id_raw,
    order_id_raw,
    quarantined_at
"""


def _where(
    batch_id: str | None,
    event_type: str | None,
    reason_code: str | None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if batch_id is not None:
        clauses.append("batch_id = %s")
        params.append(batch_id)
    if event_type is not None:
        clauses.append("event_type = %s")
        params.append(event_type)
    if reason_code is not None:
        clauses.append("%s = ANY(reason_codes)")
        params.append(reason_code)
    if not clauses:
        return "", params
    return " WHERE " + " AND ".join(clauses), params


def _row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "quarantine_id": int(row["quarantine_id"]),
        "batch_id": row["batch_id"],
        "event_type": row["event_type"],
        "reason_codes": list(row["reason_codes"] or []),
        "order_item_id_raw": row["order_item_id_raw"],
        "order_id_raw": row["order_id_raw"],
        "quarantined_at": row["quarantined_at"],
    }


def fetch_violations(
    *,
    batch_id: str | None = None,
    event_type: str | None = None,
    reason_code: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    where, params = _where(batch_id, event_type, reason_code)
    dsn = load_dsn()
    try:
        conn = connect(dsn)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(
                    f"SELECT count(*)::bigint AS total FROM silver.quarantine{where}",
                    params,
                )
                total = int(cur.fetchone()["total"])
                cur.execute(
                    f"""
                    SELECT {COLUMNS}
                    FROM silver.quarantine
                    {where}
                    ORDER BY quarantine_id DESC
                    LIMIT %s OFFSET %s
                    """,
                    [*params, limit, offset],
                )
                violations = [_row(dict(row)) for row in cur.fetchall()]
            except psycopg2.OperationalError as exc:
                raise WarehouseUnavailable(str(exc)) from exc
    finally:
        conn.close()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "violations": violations,
    }
