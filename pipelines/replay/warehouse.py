"""Warehouse-backed replay catalog, checkpoint, progress, and run history.

Batch payloads and the injected TRUE/FALSE flags live in Postgres so inject
and reset can run without local event files.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from orchestration.replay_progress import (
    INJECT_STEPS,
    RESET_STEPS,
    STEP_LABELS,
    idle_progress,
)

ROOT = Path(__file__).resolve().parents[2]
DDL_PATH = Path(__file__).resolve().parent / "001_replay_warehouse.sql"
DEFAULT_PROFILE = "anomaly_delay_spike"
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def replay_profile() -> str:
    override = os.environ.get("SUPPLYCHAIN_REPLAY_PROFILE", "").strip()
    return override or DEFAULT_PROFILE


def lock_key(profile: str) -> int:
    digest = hashlib.sha256(f"supplychainiq-replay:{profile}".encode()).hexdigest()
    return int(digest[:8], 16) % (2**31 - 1)


def apply_ddl(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL_PATH.read_text(encoding="utf-8"))
    conn.commit()


def tables_ready(conn) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('replay.batches'), to_regclass('replay.checkpoint')")
        row = cur.fetchone()
    return bool(row and row[0] and row[1])


def catalog_ready(conn, profile: str | None = None) -> bool:
    if not tables_ready(conn):
        return False
    profile = profile or replay_profile()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*)::bigint FROM replay.batches WHERE profile = %s",
            (profile,),
        )
        return int(cur.fetchone()[0]) > 0


def sha256_bytes(payload: bytes) -> str:
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


def missing_status() -> dict[str, Any]:
    return {
        "profile": None,
        "status": "missing",
        "last_release_seq": 0,
        "last_batch_id": None,
        "watermark": None,
        "total_steps": 0,
        "released_count": 0,
        "updated_at": None,
        "next_batch": None,
    }


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def fetch_status(conn, profile: str | None = None) -> dict[str, Any]:
    profile = profile or replay_profile()
    if not tables_ready(conn):
        return missing_status()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT last_release_seq, last_batch_id, watermark, total_steps,
                   released_count, status, updated_at
            FROM replay.checkpoint
            WHERE profile = %s
            """,
            (profile,),
        )
        checkpoint = cur.fetchone()
        if checkpoint is None:
            cur.execute(
                "SELECT count(*)::bigint AS n FROM replay.batches WHERE profile = %s",
                (profile,),
            )
            total = int(cur.fetchone()["n"])
            if total == 0:
                return missing_status()
            checkpoint = {
                "last_release_seq": 0,
                "last_batch_id": None,
                "watermark": None,
                "total_steps": total,
                "released_count": 0,
                "status": "ready",
                "updated_at": None,
            }
        last_seq = int(checkpoint["last_release_seq"])
        total_steps = int(checkpoint["total_steps"] or 0)
        next_batch = None
        if last_seq < total_steps:
            cur.execute(
                """
                SELECT release_seq, batch_id, event_type, row_count, watermark_after
                FROM replay.batches
                WHERE profile = %s AND release_seq = %s
                """,
                (profile, last_seq + 1),
            )
            row = cur.fetchone()
            if row:
                next_batch = {
                    "release_seq": int(row["release_seq"]),
                    "batch_id": str(row["batch_id"]),
                    "event_type": str(row["event_type"]),
                    "row_count": int(row["row_count"]),
                    "watermark_after": None
                    if row["watermark_after"] is None
                    else str(row["watermark_after"]),
                }
        return {
            "profile": profile,
            "status": str(checkpoint["status"] or "ready"),
            "last_release_seq": last_seq,
            "last_batch_id": None
            if checkpoint["last_batch_id"] is None
            else str(checkpoint["last_batch_id"]),
            "watermark": None
            if checkpoint["watermark"] is None
            else str(checkpoint["watermark"]),
            "total_steps": total_steps,
            "released_count": int(checkpoint["released_count"] or 0),
            "updated_at": _iso(checkpoint["updated_at"]),
            "next_batch": next_batch,
        }


def fetch_batch(conn, profile: str, batch_id: str) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT profile, release_seq, batch_id, event_type, schema_version,
                   checksum, row_count, event_time_start, event_time_end,
                   watermark_after, source_name, payload, sidecar, injected,
                   injected_at
            FROM replay.batches
            WHERE profile = %s AND batch_id = %s
            """,
            (profile, batch_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    payload = row["payload"]
    if isinstance(payload, memoryview):
        payload = payload.tobytes()
    row["payload"] = bytes(payload)
    row["injected"] = bool(row["injected"])
    return dict(row)


def fetch_batch_by_seq(conn, profile: str, release_seq: int) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT batch_id
            FROM replay.batches
            WHERE profile = %s AND release_seq = %s
            """,
            (profile, release_seq),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return fetch_batch(conn, profile, str(row["batch_id"]))


def injected_count(conn, profile: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)::bigint
            FROM replay.batches
            WHERE profile = %s AND injected IS TRUE
            """,
            (profile,),
        )
        return int(cur.fetchone()[0])


def pending_row(conn, profile: str) -> dict[str, Any] | None:
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT release_seq, batch_id, started_at
            FROM replay.pending
            WHERE profile = %s
            """,
            (profile,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def write_pending(conn, profile: str, release_seq: int, batch_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO replay.pending (profile, release_seq, batch_id, started_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (profile) DO UPDATE
            SET release_seq = EXCLUDED.release_seq,
                batch_id = EXCLUDED.batch_id,
                started_at = EXCLUDED.started_at
            """,
            (profile, release_seq, batch_id),
        )


def clear_pending(conn, profile: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM replay.pending WHERE profile = %s", (profile,))


def mark_injected(conn, profile: str, batch: dict[str, Any]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE replay.batches
            SET injected = TRUE,
                injected_at = now()
            WHERE profile = %s AND batch_id = %s
            """,
            (profile, batch["batch_id"]),
        )
        cur.execute(
            """
            INSERT INTO replay.checkpoint (
                profile, last_release_seq, last_batch_id, watermark, total_steps,
                released_count, status, updated_at, notes
            ) VALUES (
                %s, %s, %s, %s,
                (SELECT count(*) FROM replay.batches WHERE profile = %s),
                %s, 'ready', now(), %s
            )
            ON CONFLICT (profile) DO UPDATE
            SET last_release_seq = EXCLUDED.last_release_seq,
                last_batch_id = EXCLUDED.last_batch_id,
                watermark = EXCLUDED.watermark,
                total_steps = EXCLUDED.total_steps,
                released_count = EXCLUDED.released_count,
                status = EXCLUDED.status,
                updated_at = EXCLUDED.updated_at,
                notes = EXCLUDED.notes
            """,
            (
                profile,
                int(batch["release_seq"]),
                batch["batch_id"],
                batch.get("watermark_after"),
                profile,
                int(batch["release_seq"]),
                "Injected from the warehouse replay catalog.",
            ),
        )


def reset_catalog(conn, profile: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE replay.batches
            SET injected = FALSE,
                injected_at = NULL
            WHERE profile = %s
            """,
            (profile,),
        )
        cur.execute(
            "SELECT count(*)::bigint FROM replay.batches WHERE profile = %s",
            (profile,),
        )
        total = int(cur.fetchone()[0])
        cur.execute(
            """
            INSERT INTO replay.checkpoint (
                profile, last_release_seq, last_batch_id, watermark, total_steps,
                released_count, status, updated_at, notes
            ) VALUES (%s, 0, NULL, NULL, %s, 0, 'ready', now(), %s)
            ON CONFLICT (profile) DO UPDATE
            SET last_release_seq = 0,
                last_batch_id = NULL,
                watermark = NULL,
                total_steps = EXCLUDED.total_steps,
                released_count = 0,
                status = 'ready',
                updated_at = now(),
                notes = EXCLUDED.notes
            """,
            (profile, total, "Reset from the web demo controls."),
        )
        cur.execute("DELETE FROM replay.pending WHERE profile = %s", (profile,))
        cur.execute("DELETE FROM replay.run_history WHERE profile = %s", (profile,))


def append_history(conn, profile: str, record: dict[str, Any]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO replay.run_history (profile, recorded_at, payload)
            VALUES (%s, now(), %s)
            """,
            (profile, Json(record)),
        )


def fetch_runs(conn, profile: str, *, limit: int, offset: int) -> dict[str, Any]:
    if not tables_ready(conn):
        return {"total": 0, "limit": limit, "offset": offset, "runs": []}
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT count(*)::bigint AS n FROM replay.run_history WHERE profile = %s",
            (profile,),
        )
        total = int(cur.fetchone()["n"])
        cur.execute(
            """
            SELECT payload
            FROM replay.run_history
            WHERE profile = %s
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """,
            (profile, limit, offset),
        )
        runs = []
        for row in cur.fetchall():
            payload = row["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            runs.append(payload)
    return {"total": total, "limit": limit, "offset": offset, "runs": runs}


def _steps_for(action: str) -> tuple[tuple[str, str], ...]:
    if action == "reset":
        return RESET_STEPS
    return INJECT_STEPS


def _progress_payload(
    *,
    action: str,
    status: str,
    steps: list[dict[str, str]],
    batch_id: str | None,
    release_seq: int | None,
    current_step: str | None,
    error: str | None,
    updated_at: str,
    target_seq: int | None = None,
    batches_completed: int = 0,
    batches_total: int = 0,
) -> dict[str, Any]:
    done_count = sum(1 for step in steps if step["status"] in {"done", "skipped"})
    return {
        "action": action,
        "status": status,
        "batch_id": batch_id,
        "release_seq": release_seq,
        "current_step": current_step,
        "done_count": done_count,
        "total_steps": len(steps),
        "steps": steps,
        "error": error,
        "updated_at": updated_at,
        "target_seq": target_seq,
        "batches_completed": batches_completed,
        "batches_total": batches_total,
    }


def read_progress(conn, profile: str | None = None) -> dict[str, Any]:
    profile = profile or replay_profile()
    if not tables_ready(conn):
        return idle_progress()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT payload FROM replay.progress WHERE profile = %s",
            (profile,),
        )
        row = cur.fetchone()
    if row is None:
        return idle_progress()
    payload = row[0]
    if isinstance(payload, str):
        payload = json.loads(payload)
    if not isinstance(payload, dict):
        return idle_progress()
    idle = idle_progress()
    idle.update({key: payload.get(key, idle[key]) for key in idle})
    if not isinstance(idle["steps"], list):
        idle["steps"] = []
    return idle


def write_progress(conn, profile: str, payload: dict[str, Any]) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO replay.progress (profile, payload, updated_at)
            VALUES (%s, %s, now())
            ON CONFLICT (profile) DO UPDATE
            SET payload = EXCLUDED.payload,
                updated_at = EXCLUDED.updated_at
            """,
            (profile, Json(payload)),
        )
    conn.commit()
    return payload


def start_progress(
    conn,
    profile: str,
    *,
    action: str,
    batch_id: str | None = None,
    release_seq: int | None = None,
    updated_at: str,
    target_seq: int | None = None,
    batches_completed: int = 0,
    batches_total: int = 0,
) -> dict[str, Any]:
    steps = [
        {"name": name, "label": label, "status": "pending"}
        for name, label in _steps_for(action)
    ]
    payload = _progress_payload(
        action=action,
        status="running",
        steps=steps,
        batch_id=batch_id,
        release_seq=release_seq,
        current_step=None,
        error=None,
        updated_at=updated_at,
        target_seq=target_seq,
        batches_completed=batches_completed,
        batches_total=batches_total,
    )
    return write_progress(conn, profile, payload)


def _update_step(
    conn,
    profile: str,
    name: str,
    status: str,
    *,
    updated_at: str,
    error: str | None = None,
    overall: str | None = None,
) -> dict[str, Any]:
    payload = read_progress(conn, profile)
    steps = []
    found = False
    for step in payload.get("steps") or []:
        row = {
            "name": str(step.get("name") or ""),
            "label": str(
                step.get("label")
                or STEP_LABELS.get(str(step.get("name") or ""), "")
            ),
            "status": str(step.get("status") or "pending"),
        }
        if row["name"] == name:
            row["status"] = status
            found = True
        steps.append(row)
    if not found:
        steps.append(
            {
                "name": name,
                "label": STEP_LABELS.get(name, name),
                "status": status,
            }
        )
    current = name if status == "running" else payload.get("current_step")
    if status in {"done", "skipped", "failed"} and payload.get("current_step") == name:
        current = name if status == "failed" else None
    written = _progress_payload(
        action=str(payload.get("action") or "next"),
        status=str(overall or payload.get("status") or "running"),
        steps=steps,
        batch_id=payload.get("batch_id"),
        release_seq=payload.get("release_seq"),
        current_step=current,
        error=error if error is not None else payload.get("error"),
        updated_at=updated_at,
        target_seq=payload.get("target_seq"),
        batches_completed=int(payload.get("batches_completed") or 0),
        batches_total=int(payload.get("batches_total") or 0),
    )
    if status == "running":
        written["current_step"] = name
    return write_progress(conn, profile, written)


def mark_step_running(conn, profile: str, name: str, *, updated_at: str) -> dict[str, Any]:
    return _update_step(
        conn, profile, name, "running", updated_at=updated_at, overall="running"
    )


def mark_step_done(
    conn, profile: str, name: str, *, updated_at: str, skipped: bool = False
) -> dict[str, Any]:
    return _update_step(
        conn,
        profile,
        name,
        "skipped" if skipped else "done",
        updated_at=updated_at,
        overall="running",
    )


def mark_step_failed(
    conn, profile: str, name: str, *, updated_at: str, error: str
) -> dict[str, Any]:
    return _update_step(
        conn,
        profile,
        name,
        "failed",
        updated_at=updated_at,
        error=error,
        overall="failed",
    )


def update_batch_counts(
    conn,
    profile: str,
    *,
    batches_completed: int,
    batches_total: int,
    updated_at: str,
) -> dict[str, Any]:
    payload = read_progress(conn, profile)
    steps = [
        {
            "name": str(step.get("name") or ""),
            "label": str(step.get("label") or ""),
            "status": str(step.get("status") or "pending"),
        }
        for step in payload.get("steps") or []
    ]
    written = _progress_payload(
        action=str(payload.get("action") or "until"),
        status=str(payload.get("status") or "running"),
        steps=steps,
        batch_id=payload.get("batch_id"),
        release_seq=payload.get("release_seq"),
        current_step=payload.get("current_step"),
        error=payload.get("error"),
        updated_at=updated_at,
        target_seq=payload.get("target_seq"),
        batches_completed=batches_completed,
        batches_total=batches_total,
    )
    return write_progress(conn, profile, written)


def finish_progress(conn, profile: str, *, updated_at: str) -> dict[str, Any]:
    payload = read_progress(conn, profile)
    steps = []
    for step in payload.get("steps") or []:
        status = str(step.get("status") or "pending")
        if status in {"pending", "running"}:
            status = "done"
        steps.append(
            {
                "name": str(step.get("name") or ""),
                "label": str(step.get("label") or ""),
                "status": status,
            }
        )
    batches_total = int(payload.get("batches_total") or 0)
    batches_completed = int(payload.get("batches_completed") or 0)
    if batches_total > 0:
        batches_completed = batches_total
    written = _progress_payload(
        action=str(payload.get("action") or "next"),
        status="ok",
        steps=steps,
        batch_id=payload.get("batch_id"),
        release_seq=payload.get("release_seq"),
        current_step=None,
        error=None,
        updated_at=updated_at,
        target_seq=payload.get("target_seq"),
        batches_completed=batches_completed,
        batches_total=batches_total,
    )
    return write_progress(conn, profile, written)


def fail_progress(conn, profile: str, *, updated_at: str, error: str) -> dict[str, Any]:
    payload = read_progress(conn, profile)
    if payload.get("status") == "idle":
        return payload
    steps = []
    current = payload.get("current_step")
    marked = False
    for step in payload.get("steps") or []:
        status = str(step.get("status") or "pending")
        name = str(step.get("name") or "")
        if status == "running" or (not marked and current and name == current):
            status = "failed"
            marked = True
            current = name
        steps.append(
            {
                "name": name,
                "label": str(step.get("label") or ""),
                "status": status,
            }
        )
    written = _progress_payload(
        action=str(payload.get("action") or "next"),
        status="failed",
        steps=steps,
        batch_id=payload.get("batch_id"),
        release_seq=payload.get("release_seq"),
        current_step=current,
        error=error,
        updated_at=updated_at,
        target_seq=payload.get("target_seq"),
        batches_completed=int(payload.get("batches_completed") or 0),
        batches_total=int(payload.get("batches_total") or 0),
    )
    return write_progress(conn, profile, written)


class ReplayLock:
    """Session advisory lock held for one inject or reset."""

    def __init__(self, conn, profile: str):
        self.conn = conn
        self.profile = profile
        self.held = False

    def acquire(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (lock_key(self.profile),))
            locked = bool(cur.fetchone()[0])
        self.conn.commit()
        if not locked:
            raise RuntimeError("A replay job is already running.")
        self.held = True

    def release(self) -> None:
        if not self.held:
            return
        with self.conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_unlock(%s)", (lock_key(self.profile),))
        self.conn.commit()
        self.held = False


def connect_dsn(dsn: str):
    return psycopg2.connect(dsn, connect_timeout=8)
