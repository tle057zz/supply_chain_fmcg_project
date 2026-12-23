"""Reset the demo replay, or inject the next batch through run-once.

Reset clears replay Bronze, Silver, and Gold rows on the warehouse, then
returns the local checkpoint to sequence 0. Day 1 seed tables stay in place.
Inject next calls the same locked run-once path as the scheduler.
"""

from __future__ import annotations

import fcntl
from pathlib import Path
from typing import Any

import psycopg2

from backend.app.db import DEFAULT_ENV, WarehouseUnavailable, connect, load_dsn
from backend.app.replay import fetch_replay
from backend.app.runs import history_path
from orchestration.replay_progress import (
    fail_progress,
    finish_progress,
    mark_step_done,
    mark_step_running,
    read_progress,
    start_progress,
    update_batch_counts,
)
from orchestration.run_once import PENDING_NAME, execute_run
from pipelines.replay.replay_checkpoint import (
    Checkpoint,
    append_history,
    load_schedule,
    save_checkpoint,
    utc_now,
)

ROOT = Path(__file__).resolve().parents[2]
LOCK_NAME = "run_once.lock"
RELEASE_HISTORY_NAME = "release_history.jsonl"

# Replay tables only. Day 1 seed tables are intentionally absent.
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


def replay_dirs() -> tuple[Path, Path]:
    events = history_path().parent
    incoming = ROOT / "data" / "batches" / "incoming" / events.name
    return events, incoming


def _acquire_lock(events_dir: Path):
    events_dir.mkdir(parents=True, exist_ok=True)
    lock = (events_dir / LOCK_NAME).open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        lock.close()
        raise ReplayBusy("A replay job is already running.") from exc
    return lock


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


def reset_local_replay(events_dir: Path, incoming_dir: Path) -> None:
    schedule_path = events_dir / "release_schedule.json"
    if not schedule_path.is_file():
        raise ReplayControlError("Release schedule is missing.")
    try:
        steps = load_schedule(schedule_path)
    except SystemExit as exc:
        raise ReplayControlError(str(exc)) from exc
    checkpoint = Checkpoint.initial(
        profile=events_dir.name,
        schedule_path=schedule_path,
        events_dir=events_dir,
        incoming_dir=incoming_dir,
        total_steps=len(steps),
    )
    checkpoint.notes = "Reset from the web demo controls."
    checkpoint.updated_at = utc_now()
    save_checkpoint(events_dir / "checkpoint.json", checkpoint)
    append_history(
        events_dir / RELEASE_HISTORY_NAME,
        {
            "at": utc_now(),
            "action": "reset",
            "to_seq": 0,
            "last_batch_id": None,
            "watermark": None,
        },
    )
    pending = events_dir / PENDING_NAME
    if pending.exists():
        pending.unlink()
    history = events_dir / "run_history.jsonl"
    if history.exists():
        history.write_text("", encoding="utf-8")
    if incoming_dir.exists():
        for child in incoming_dir.iterdir():
            if child.is_file():
                child.unlink()


def fetch_progress(events_dir: Path | None = None) -> dict[str, Any]:
    directory = events_dir or replay_dirs()[0]
    return read_progress(directory)


def reset_demo() -> dict[str, Any]:
    events_dir, incoming_dir = replay_dirs()
    lock = _acquire_lock(events_dir)
    try:
        start_progress(
            events_dir,
            action="reset",
            release_seq=0,
            updated_at=utc_now(),
        )
        try:
            mark_step_running(events_dir, "warehouse", updated_at=utc_now())
            clear_replay_warehouse()
            mark_step_done(events_dir, "warehouse", updated_at=utc_now())
            mark_step_running(events_dir, "checkpoint", updated_at=utc_now())
            reset_local_replay(events_dir, incoming_dir)
            mark_step_done(events_dir, "checkpoint", updated_at=utc_now())
            finish_progress(events_dir, updated_at=utc_now())
        except Exception as exc:
            fail_progress(events_dir, updated_at=utc_now(), error=str(exc))
            raise
    finally:
        lock.close()
    return {
        "action": "reset",
        "status": "ok",
        "replay": fetch_replay(events_dir),
        "batch_id": None,
        "release_seq": 0,
        "snapshot_at": None,
    }


def _run_inject(
    events_dir: Path,
    incoming_dir: Path,
    **kwargs: Any,
) -> dict[str, Any]:
    try:
        return execute_run(events_dir, incoming_dir, DEFAULT_ENV, **kwargs)
    except RuntimeError as exc:
        message = str(exc)
        if "already active" in message:
            raise ReplayBusy(message) from exc
        raise ReplayControlError(message) from exc


def inject_next() -> dict[str, Any]:
    events_dir, incoming_dir = replay_dirs()
    record = _run_inject(events_dir, incoming_dir)
    replay = fetch_replay(events_dir)
    return {
        "action": "next",
        "status": str(record.get("status") or "ok"),
        "replay": replay,
        "batch_id": record.get("batch_id"),
        "release_seq": record.get("release_seq"),
        "snapshot_at": record.get("snapshot_at"),
    }


def inject_until(batch_number: int) -> dict[str, Any]:
    events_dir, incoming_dir = replay_dirs()
    replay = fetch_replay(events_dir)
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
    pending_path = events_dir / PENDING_NAME
    while True:
        current = fetch_replay(events_dir)
        released = int(current.get("released_count") or 0)
        pending = pending_path.exists()
        if released >= batch_number and not pending:
            break
        record = _run_inject(
            events_dir,
            incoming_dir,
            progress_action="until",
            progress_target_seq=batch_number,
            progress_batches_completed=completed,
            progress_batches_total=batches_total,
            complete_progress=False,
        )
        if record.get("status") == "idle":
            break
        completed += 1
        update_batch_counts(
            events_dir,
            batches_completed=completed,
            batches_total=batches_total,
            updated_at=utc_now(),
        )
        if completed > batches_total + 1:
            raise ReplayControlError("Inject until batch did not reach the requested batch.")

    finish_progress(events_dir, updated_at=utc_now())
    replay = fetch_replay(events_dir)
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
