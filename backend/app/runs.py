"""Read orchestration run history. The file is local JSONL, not a warehouse table."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.app.schemas import PipelineRun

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


def fetch_runs(*, limit: int, offset: int, path: Path | None = None) -> dict[str, Any]:
    source = path or history_path()
    if not source.is_file():
        return {"total": 0, "limit": limit, "offset": offset, "runs": []}
    try:
        text = source.read_text(encoding="utf-8")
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
