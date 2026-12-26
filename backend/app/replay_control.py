"""Reset the demo replay, or inject the next batch from the warehouse catalog.

Reset clears replay Bronze, Silver, and Gold rows, then sets every
replay.batches.injected flag to FALSE and returns the checkpoint to
sequence 0. Day 1 seed tables and stored batch payloads stay in place.
Inject next publishes the next FALSE batch and sets that flag to TRUE.
"""

from __future__ import annotations

from typing import Any

import psycopg2

from backend.app.db import DEFAULT_ENV, WarehouseUnavailable, connect, load_dsn
from backend.app.replay import fetch_replay
from orchestration.run_once_warehouse import execute_warehouse_run
from pipelines.replay.warehouse import (
    ReplayLock,
    apply_ddl,
    fail_progress,
    finish_progress,
    mark_step_done,
    mark_step_running,
    pending_row,
    read_progress,
    replay_profile,
    catalog_ready,
    reset_catalog,
    start_progress,
    update_batch_counts,
    utc_now,
)

# Replay tables only. Day 1 seed tables and the replay catalog stay in place.
REPLAY_TABLES = (
    "gold.action_tasks",
    "gold.decision_history",
    "gold.ai_recommendations",
    "gold.business_alerts",
    "gold.feature_delivery_risk",
    "gold.delivery_risk_publish",
    "gold.chart_by_market_mode",
    "gold.chart_monthly_orders",
    "gold.chart_monthly_late",
    "gold.chart_by_region",
    "gold.chart_daily",
    "gold.chart_publish",
    "gold.kpi_by_market_mode",
    "gold.kpi_totals",
    "gold.fact_shipping_outcomes",
    "gold.fact_order_items",
    "gold.fact_orders",
    "gold.dim_market_region",
    "gold.dim_shipping_mode",
    "gold.dim_product",
    "gold.dim_date",
    "gold.publish_runs",
    "silver.quarantine",
    "silver.order_events",
    "silver.shipping_outcomes",
    "silver.publish_batches",
    "bronze.order_events",
    "bronze.shipping_outcomes",
    "bronze.ingest_batches",
)

SEED_TABLES = (
    "bronze.order_items",
    "bronze.access_logs",
    "bronze.data_dictionary",
)


class ReplayBusy(Exception):
    """Another replay job already holds the schedule lock."""


class ReplayControlError(Exception):
    """Reset or inject could not finish."""


class ReplayControlInvalid(Exception):
    """The requested replay control input is not allowed."""


def _connect():
    try:
        return connect(load_dsn())
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    except WarehouseUnavailable:
        raise


def _existing_tables(cur, tables: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for table in tables:
        cur.execute("SELECT to_regclass(%s)", (table,))
        row = cur.fetchone()
        if row and row[0]:
            found.append(table)
    return found


def clear_replay_warehouse(dsn: str | None = None) -> dict[str, int]:
    """Delete replay rows. Leave the Day 1 seed tables unchanged."""
    resolved = dsn or load_dsn()
    try:
        conn = connect(resolved)
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    seed_before: dict[str, int] = {}
    try:
        with conn.cursor() as cur:
            for table in SEED_TABLES:
                cur.execute("SELECT to_regclass(%s)", (table,))
                row = cur.fetchone()
                if row and row[0]:
                    cur.execute(f"SELECT count(*)::bigint FROM {table}")
                    seed_before[table] = int(cur.fetchone()[0])
            existing = _existing_tables(cur, REPLAY_TABLES)
            if existing:
                cur.execute(
                    "TRUNCATE TABLE "
                    + ", ".join(existing)
                    + " RESTART IDENTITY CASCADE"
                )
            for table, before in seed_before.items():
                cur.execute(f"SELECT count(*)::bigint FROM {table}")
                after = int(cur.fetchone()[0])
                if after != before:
                    raise ReplayControlError(
                        f"Reset changed seed table {table}."
                    )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return seed_before


def fetch_progress() -> dict[str, Any]:
    conn = _connect()
    try:
        return read_progress(conn, replay_profile())
    finally:
        conn.close()


def _with_lock(profile: str):
    conn = _connect()
    lock = ReplayLock(conn, profile)
    try:
        lock.acquire()
    except RuntimeError as exc:
        conn.close()
        raise ReplayBusy(str(exc)) from exc
    return conn, lock


def reset_demo() -> dict[str, Any]:
    profile = replay_profile()
    conn, lock = _with_lock(profile)
    try:
        apply_ddl(conn)
        if not catalog_ready(conn, profile):
            raise ReplayControlError("Replay batches are not published.")
        start_progress(
            conn,
            profile,
            action="reset",
            release_seq=0,
            updated_at=utc_now(),
        )
        try:
            mark_step_running(conn, profile, "warehouse", updated_at=utc_now())
            clear_replay_warehouse()
            mark_step_done(conn, profile, "warehouse", updated_at=utc_now())
            mark_step_running(conn, profile, "checkpoint", updated_at=utc_now())
            reset_catalog(conn, profile)
            conn.commit()
            mark_step_done(conn, profile, "checkpoint", updated_at=utc_now())
            finish_progress(conn, profile, updated_at=utc_now())
        except Exception as exc:
            fail_progress(conn, profile, updated_at=utc_now(), error=str(exc))
            raise
    finally:
        lock.release()
        conn.close()
    return {
        "action": "reset",
        "status": "ok",
        "replay": fetch_replay(),
        "batch_id": None,
        "release_seq": 0,
        "snapshot_at": None,
    }


def _run_inject(**kwargs: Any) -> dict[str, Any]:
    try:
        return execute_warehouse_run(DEFAULT_ENV, **kwargs)
    except RuntimeError as exc:
        message = str(exc)
        if "already running" in message or "already active" in message:
            raise ReplayBusy(message) from exc
        raise ReplayControlError(message) from exc


def inject_next() -> dict[str, Any]:
    record = _run_inject()
    replay = fetch_replay()
    return {
        "action": "next",
        "status": str(record.get("status") or "ok"),
        "replay": replay,
        "batch_id": record.get("batch_id"),
        "release_seq": record.get("release_seq"),
        "snapshot_at": record.get("snapshot_at"),
    }


def inject_until(batch_number: int) -> dict[str, Any]:
    replay = fetch_replay()
    injected = int(replay.get("released_count") or 0)
    total = int(replay.get("total_steps") or 0)
    if batch_number <= injected:
        raise ReplayControlInvalid(
            "Batch number must be higher than the number of injected batches "
            f"({injected})."
        )
    if total <= 0 or batch_number > total:
        raise ReplayControlInvalid(
            f"Batch number cannot be higher than the total batches ({total})."
        )

    batches_total = batch_number - injected
    completed = 0
    record: dict[str, Any] | None = None
    profile = replay_profile()
    while True:
        current = fetch_replay()
        released = int(current.get("released_count") or 0)
        conn = _connect()
        try:
            pending = pending_row(conn, profile) is not None
        finally:
            conn.close()
        if released >= batch_number and not pending:
            break
        record = _run_inject(
            progress_action="until",
            progress_target_seq=batch_number,
            progress_batches_completed=completed,
            progress_batches_total=batches_total,
            complete_progress=False,
        )
        if record.get("status") == "idle":
            break
        completed += 1
        conn = _connect()
        try:
            update_batch_counts(
                conn,
                profile,
                batches_completed=completed,
                batches_total=batches_total,
                updated_at=utc_now(),
            )
        finally:
            conn.close()
        if completed > batches_total + 1:
            raise ReplayControlError("Inject until batch did not reach the requested batch.")

    conn = _connect()
    try:
        finish_progress(conn, profile, updated_at=utc_now())
    finally:
        conn.close()
    replay = fetch_replay()
    if int(replay.get("released_count") or 0) < batch_number:
        raise ReplayControlError(
            f"Inject stopped at batch {replay.get('released_count')} before {batch_number}."
        )
    return {
        "action": "until",
        "status": "ok",
        "replay": replay,
        "batch_id": None if record is None else record.get("batch_id"),
        "release_seq": replay.get("last_release_seq"),
        "snapshot_at": None if record is None else record.get("snapshot_at"),
    }
