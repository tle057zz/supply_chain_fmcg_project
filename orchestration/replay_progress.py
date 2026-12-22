"""Live Reset and Inject progress for the web header.

The file lives next to the replay checkpoint so a GET can read it while
run-once is still working.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipelines.replay.replay_checkpoint import atomic_write_json

PROGRESS_NAME = "replay_progress.json"

INJECT_STEPS = (
    ("release", "Release batch"),
    ("bronze", "Load Bronze"),
    ("silver", "Build Silver"),
    ("gold", "Publish Gold"),
    ("reconcile:pipeline", "Reconcile pipeline"),
    ("reconcile:freshness", "Reconcile freshness"),
    ("anomaly", "Detect alerts"),
    ("recommendations", "Save recommendations"),
)

RESET_STEPS = (
    ("warehouse", "Clear replay tables"),
    ("checkpoint", "Reset checkpoint"),
)

STEP_LABELS = dict(INJECT_STEPS + RESET_STEPS)


def progress_path(events_dir: Path) -> Path:
    return events_dir / PROGRESS_NAME


def idle_progress() -> dict[str, Any]:
    return {
        "action": None,
        "status": "idle",
        "batch_id": None,
        "release_seq": None,
        "current_step": None,
        "done_count": 0,
        "total_steps": 0,
        "steps": [],
        "error": None,
        "updated_at": None,
        "target_seq": None,
        "batches_completed": 0,
        "batches_total": 0,
    }


def _steps_for(action: str) -> tuple[tuple[str, str], ...]:
    if action == "reset":
        return RESET_STEPS
    return INJECT_STEPS


def _payload(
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


def read_progress(events_dir: Path) -> dict[str, Any]:
    path = progress_path(events_dir)
    if not path.is_file():
        return idle_progress()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return idle_progress()
    if not isinstance(payload, dict):
        return idle_progress()
    idle = idle_progress()
    idle.update({key: payload.get(key, idle[key]) for key in idle})
    if not isinstance(idle["steps"], list):
        idle["steps"] = []
    return idle


def start_progress(
    events_dir: Path,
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
    payload = _payload(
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
    atomic_write_json(progress_path(events_dir), payload)
    return payload


def _update_step(
    events_dir: Path,
    name: str,
    status: str,
    *,
    updated_at: str,
    error: str | None = None,
    overall: str | None = None,
) -> dict[str, Any]:
    payload = read_progress(events_dir)
    steps = []
    found = False
    for step in payload.get("steps") or []:
        row = {
            "name": str(step.get("name") or ""),
            "label": str(step.get("label") or STEP_LABELS.get(str(step.get("name") or ""), "")),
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
    next_status = overall or payload.get("status") or "running"
    written = _payload(
        action=str(payload.get("action") or "next"),
        status=str(next_status),
        steps=steps,
        batch_id=payload.get("batch_id"),
        release_seq=payload.get("release_seq"),
        current_step=current if status == "running" else current,
        error=error if error is not None else payload.get("error"),
        updated_at=updated_at,
        target_seq=payload.get("target_seq"),
        batches_completed=int(payload.get("batches_completed") or 0),
        batches_total=int(payload.get("batches_total") or 0),
    )
    if status == "running":
        written["current_step"] = name
    atomic_write_json(progress_path(events_dir), written)
    return written


def mark_step_running(events_dir: Path, name: str, *, updated_at: str) -> dict[str, Any]:
    return _update_step(events_dir, name, "running", updated_at=updated_at, overall="running")


def mark_step_done(
    events_dir: Path, name: str, *, updated_at: str, skipped: bool = False
) -> dict[str, Any]:
    return _update_step(
        events_dir,
        name,
        "skipped" if skipped else "done",
        updated_at=updated_at,
        overall="running",
    )


def mark_step_failed(
    events_dir: Path, name: str, *, updated_at: str, error: str
) -> dict[str, Any]:
    return _update_step(
        events_dir,
        name,
        "failed",
        updated_at=updated_at,
        error=error,
        overall="failed",
    )


def update_batch_counts(
    events_dir: Path,
    *,
    batches_completed: int,
    batches_total: int,
    updated_at: str,
) -> dict[str, Any]:
    payload = read_progress(events_dir)
    steps = []
    for step in payload.get("steps") or []:
        steps.append(
            {
                "name": str(step.get("name") or ""),
                "label": str(step.get("label") or ""),
                "status": str(step.get("status") or "pending"),
            }
        )
    written = _payload(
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
    atomic_write_json(progress_path(events_dir), written)
    return written


def finish_progress(events_dir: Path, *, updated_at: str) -> dict[str, Any]:
    payload = read_progress(events_dir)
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
    written = _payload(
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
    atomic_write_json(progress_path(events_dir), written)
    return written


def fail_progress(events_dir: Path, *, updated_at: str, error: str) -> dict[str, Any]:
    payload = read_progress(events_dir)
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
    written = _payload(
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
    atomic_write_json(progress_path(events_dir), written)
    return written
