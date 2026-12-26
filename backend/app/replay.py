"""Read the warehouse replay checkpoint. Does not release a batch."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import psycopg2

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from pipelines.replay.warehouse import fetch_status, replay_profile


class ReplayInvalid(Exception):
    """The checkpoint or release schedule could not be parsed."""


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise ReplayInvalid(f"Could not read {path.name}.") from exc


def _next_batch(steps: list[Any], last_release_seq: int) -> dict[str, Any] | None:
    if last_release_seq < 0 or last_release_seq >= len(steps):
        return None
    step = steps[last_release_seq]
    if not isinstance(step, dict):
        raise ReplayInvalid("Release schedule step is invalid.")
    try:
        release_seq = int(step["release_seq"])
        batch_id = str(step["batch_id"])
        event_type = str(step["event_type"])
        row_count = int(step["row_count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ReplayInvalid("Release schedule step is invalid.") from exc
    watermark = step.get("watermark_after")
    return {
        "release_seq": release_seq,
        "batch_id": batch_id,
        "event_type": event_type,
        "row_count": row_count,
        "watermark_after": None if watermark is None else str(watermark),
    }


def _missing() -> dict[str, Any]:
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


def fetch_replay_files(events_dir: Path) -> dict[str, Any]:
    checkpoint_path = events_dir / "checkpoint.json"
    if not checkpoint_path.is_file():
        return _missing()
    payload = _load_json(checkpoint_path)
    if not isinstance(payload, dict):
        raise ReplayInvalid("Replay checkpoint is invalid.")
    try:
        last_release_seq = int(payload["last_release_seq"])
        total_steps = int(payload.get("total_steps") or 0)
        released_count = int(payload.get("released_count") or 0)
    except (KeyError, TypeError, ValueError) as exc:
        raise ReplayInvalid("Replay checkpoint is invalid.") from exc
    schedule_path = events_dir / "release_schedule.json"
    next_batch = None
    if schedule_path.is_file():
        schedule = _load_json(schedule_path)
        steps = schedule.get("steps") if isinstance(schedule, dict) else None
        if not isinstance(steps, list):
            raise ReplayInvalid("Release schedule is invalid.")
        next_batch = _next_batch(steps, last_release_seq)
        if total_steps == 0:
            total_steps = len(steps)
    watermark = payload.get("watermark")
    updated_at = payload.get("updated_at")
    last_batch_id = payload.get("last_batch_id")
    return {
        "profile": payload.get("profile"),
        "status": str(payload.get("status") or "ready"),
        "last_release_seq": last_release_seq,
        "last_batch_id": None if last_batch_id is None else str(last_batch_id),
        "watermark": None if watermark is None else str(watermark),
        "total_steps": total_steps,
        "released_count": released_count,
        "updated_at": None if updated_at is None else str(updated_at),
        "next_batch": next_batch,
    }


def fetch_replay(events_dir: Path | None = None) -> dict[str, Any]:
    if events_dir is not None:
        return fetch_replay_files(events_dir)
    try:
        conn = connect(load_dsn())
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        return fetch_status(conn, replay_profile())
    except psycopg2.Error as exc:
        raise ReplayInvalid("Replay checkpoint is invalid.") from exc
    finally:
        conn.close()
