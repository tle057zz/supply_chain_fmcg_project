"""Read orchestration run history from the warehouse replay catalog."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import psycopg2
from pydantic import ValidationError

from backend.app.db import WarehouseUnavailable, connect, load_dsn
from backend.app.schemas import PipelineRun
from pipelines.replay.warehouse import fetch_runs as fetch_warehouse_runs
from pipelines.replay.warehouse import replay_profile

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVENTS = ROOT / "data" / "batches" / "events" / "anomaly_delay_spike"
HISTORY_NAME = "run_history.jsonl"


class HistoryUnreadable(Exception):
    """The run-history file exists but could not be read."""


class HistoryInvalid(Exception):
    def __init__(self, line_number: int) -> None:
        self.line_number = line_number
        super().__init__(f"Run history line {line_number} is invalid.")


def history_path() -> Path:
    override = os.environ.get("SUPPLYCHAIN_EVENTS_DIR", "").strip()
    events = Path(override) if override else DEFAULT_EVENTS
    if not events.is_absolute():
        events = ROOT / events
    return events / HISTORY_NAME


def fetch_runs_file(*, limit: int, offset: int, path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"total": 0, "limit": limit, "offset": offset, "runs": []}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HistoryUnreadable() from exc
    runs: list[PipelineRun] = []
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
            runs.append(PipelineRun.model_validate(payload))
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            raise HistoryInvalid(line_number) from exc
    runs.reverse()
    page = runs[offset : offset + limit]
    return {
        "total": len(runs),
        "limit": limit,
        "offset": offset,
        "runs": page,
    }


def fetch_runs(*, limit: int, offset: int, path: Path | None = None) -> dict[str, Any]:
    if path is not None:
        return fetch_runs_file(limit=limit, offset=offset, path=path)
    try:
        conn = connect(load_dsn())
    except psycopg2.OperationalError as exc:
        raise WarehouseUnavailable(str(exc)) from exc
    try:
        payload = fetch_warehouse_runs(
            conn, replay_profile(), limit=limit, offset=offset
        )
    except psycopg2.Error as exc:
        raise HistoryUnreadable() from exc
    finally:
        conn.close()
    runs: list[PipelineRun] = []
    for index, item in enumerate(payload["runs"], start=1):
        try:
            runs.append(PipelineRun.model_validate(item))
        except (ValidationError, TypeError) as exc:
            raise HistoryInvalid(index) from exc
    return {
        "total": payload["total"],
        "limit": limit,
        "offset": offset,
        "runs": runs,
    }
