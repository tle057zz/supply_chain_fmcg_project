"""Release and reconcile one scheduled replay batch, then detect late-rate alerts and save recommendations."""

from __future__ import annotations

import argparse
import fcntl
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pipelines.replay.replay_checkpoint import (
    append_history,
    atomic_write_json,
    load_checkpoint,
    load_schedule,
)


ROOT = Path(__file__).resolve().parents[1]
BATCHES = ROOT / "data" / "batches"
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"
PENDING_NAME = "run_once_pending.json"
HISTORY_NAME = "run_history.jsonl"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class RunContext:
    stages: list[dict[str, Any]] = field(default_factory=list)
    batch_id: str | None = None
    release_seq: int | None = None
    recovered: bool = False
    watermark: str | None = None
    accepted_count: int | None = None
    quarantined_count: int | None = None
    snapshot_at: str | None = None


def run_stage(
    name: str, batch_id: str, script: str, *args: str, ctx: RunContext | None = None
) -> None:
    print(f"[{name}] batch={batch_id}", flush=True)
    try:
        subprocess.run(
            [sys.executable, str(ROOT / script), *args], cwd=ROOT, check=True
        )
    except subprocess.CalledProcessError as exc:
        if ctx is not None:
            ctx.stages.append(
                {
                    "name": name,
                    "status": "failed",
                    "exit_code": exc.returncode,
                }
            )
        raise RuntimeError(
            f"{name} failed for {batch_id} (exit {exc.returncode}). "
            "Fix the error and rerun with the same options "
            "(pending work recovers automatically)."
        ) from exc
    if ctx is not None:
        ctx.stages.append({"name": name, "status": "ok"})


def checkpoint_seq(path: Path, steps: list[dict]) -> int:
    checkpoint = load_checkpoint(path)
    if checkpoint is None:
        return 0
    seq = int(checkpoint["last_release_seq"])
    if not 0 <= seq <= len(steps):
        raise RuntimeError(f"Checkpoint sequence {seq} is outside the release schedule.")
    expected_batch = steps[seq - 1]["batch_id"] if seq else None
    if checkpoint["last_batch_id"] != expected_batch:
        raise RuntimeError("Checkpoint batch ID does not match the release schedule.")
    return seq


def parse_db_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip().lower()] = value.strip()
    return values


def resolve_dsn(env: dict[str, str]) -> str:
    dsn = env.get("external database url") or env.get("database url")
    if not dsn:
        raise RuntimeError("No External Database URL found in env file.")
    parsed = urlparse(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if "sslmode" not in query:
        # Match pipeline helpers for hosted URLs; local socket DSNs set sslmode=disable.
        query["sslmode"] = "require"
    return urlunparse(parsed._replace(query=urlencode(query)))


def enrich_metrics(ctx: RunContext, env_file: Path) -> None:
    """Best-effort Silver counts + Gold freshness for the run history record."""
    if not ctx.batch_id:
        return
    try:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        dsn = resolve_dsn(parse_db_env(env_file))
        with psycopg2.connect(dsn, connect_timeout=8) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT accepted_count, quarantined_count
                    FROM silver.publish_batches
                    WHERE batch_id = %s
                    """,
                    (ctx.batch_id,),
                )
                row = cur.fetchone()
                if row:
                    ctx.accepted_count = row["accepted_count"]
                    ctx.quarantined_count = row["quarantined_count"]
                cur.execute(
                    """
                    SELECT snapshot_at
                    FROM gold.current_snapshot
                    """
                )
                snap = cur.fetchone()
                if snap and snap["snapshot_at"] is not None:
                    value = snap["snapshot_at"]
                    ctx.snapshot_at = (
                        value.isoformat() if hasattr(value, "isoformat") else str(value)
                    )
    except Exception as exc:  # noqa: BLE001 — history enrichment must not fail the job
        print(f"[history] metrics unavailable: {exc}", flush=True)


def history_record(
    *,
    status: str,
    ctx: RunContext,
    started_at: str,
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "at": utc_now(),
        "started_at": started_at,
        "status": status,
        "batch_id": ctx.batch_id,
        "release_seq": ctx.release_seq,
        "recovered": ctx.recovered,
        "watermark": ctx.watermark,
        "accepted_count": ctx.accepted_count,
        "quarantined_count": ctx.quarantined_count,
        "snapshot_at": ctx.snapshot_at,
        "stages": list(ctx.stages),
        "error": error,
    }


def run_locked(
    events_dir: Path,
    incoming_dir: Path,
    env_file: Path,
    *,
    resume: bool,
    ctx: RunContext | None = None,
) -> dict[str, Any]:
    ctx = ctx or RunContext()
    steps = load_schedule(events_dir / "release_schedule.json")
    checkpoint_path = events_dir / "checkpoint.json"
    seq = checkpoint_seq(checkpoint_path, steps)
    pending_path = events_dir / PENDING_NAME
    target_config = {"incoming_dir": str(incoming_dir), "env_file": str(env_file)}

    if pending_path.exists():
        pending = json.loads(pending_path.read_text(encoding="utf-8"))
        batch_id = pending["batch_id"]
        if any(pending.get(key) != value for key, value in target_config.items()):
            raise RuntimeError(
                "Pending recovery requires the original --incoming-dir and --env-file."
            )
        target_seq = int(pending["release_seq"])
        if (
            not 1 <= target_seq <= len(steps)
            or seq not in {target_seq - 1, target_seq}
            or steps[target_seq - 1]["batch_id"] != batch_id
        ):
            raise RuntimeError("Pending batch does not match the checkpoint and schedule.")
        ctx.recovered = True
        print(
            f"[recover] finishing pending batch={batch_id} "
            f"release_seq={target_seq}",
            flush=True,
        )
    else:
        if resume:
            raise RuntimeError("There is no pending run to resume.")
        if seq == len(steps):
            print("Replay complete — no batch released.")
            cp = load_checkpoint(checkpoint_path) or {}
            ctx.watermark = cp.get("watermark")
            ctx.release_seq = seq
            ctx.batch_id = cp.get("last_batch_id")
            return {"status": "idle", "ctx": ctx}
        target_seq = seq + 1
        batch_id = steps[seq]["batch_id"]

    ctx.batch_id = batch_id
    ctx.release_seq = target_seq

    if not env_file.is_file():
        raise RuntimeError(f"Missing database configuration: {env_file}")

    if not pending_path.exists():
        # Record intent before replay can advance the watermark.
        atomic_write_json(
            pending_path,
            {"release_seq": target_seq, "batch_id": batch_id, **target_config},
        )

    if seq < target_seq:
        run_stage(
            "release",
            batch_id,
            "pipelines/replay/replay_checkpoint.py",
            "--events-dir",
            str(events_dir),
            "--incoming-dir",
            str(incoming_dir),
            "next",
            "--count",
            "1",
            ctx=ctx,
        )
        if checkpoint_seq(checkpoint_path, steps) != target_seq:
            raise RuntimeError(
                "Release did not advance to the expected checkpoint. "
                "Inspect the replay state, then rerun with the same options."
            )
    else:
        print(f"[release] batch={batch_id} already released; continuing", flush=True)
        ctx.stages.append({"name": "release", "status": "skipped"})

    db_args = ("--env-file", str(env_file))
    run_stage(
        "bronze",
        batch_id,
        "pipelines/ingestion/ingest_bronze_batch.py",
        *db_args,
        "--incoming-dir",
        str(incoming_dir),
        "--batch-id",
        batch_id,
        ctx=ctx,
    )
    run_stage(
        "silver",
        batch_id,
        "pipelines/silver/build_silver.py",
        *db_args,
        "--batch-id",
        batch_id,
        ctx=ctx,
    )
    run_stage(
        "gold", batch_id, "pipelines/gold/build_gold.py", *db_args, ctx=ctx
    )
    for scope in ("pipeline", "freshness"):
        run_stage(
            f"reconcile:{scope}",
            batch_id,
            "pipelines/gold/reconcile_gold.py",
            *db_args,
            "--scope",
            scope,
            ctx=ctx,
        )
    run_stage(
        "anomaly",
        batch_id,
        "pipelines/gold/detect_delay_anomaly.py",
        *db_args,
        ctx=ctx,
    )
    run_stage(
        "recommendations",
        batch_id,
        "pipelines/gold/publish_recommendations.py",
        *db_args,
        ctx=ctx,
    )
    pending_path.unlink()
    cp = load_checkpoint(checkpoint_path) or {}
    ctx.watermark = cp.get("watermark")
    enrich_metrics(ctx, env_file)
    print(f"Reconciled batch={batch_id} release_seq={target_seq}.")
    return {"status": "ok", "ctx": ctx}


def execute_run(
    events_dir: Path,
    incoming_dir: Path,
    env_file: Path,
    *,
    resume: bool = False,
    history_path: Path | None = None,
) -> dict[str, Any]:
    """Acquire the schedule lock, run one batch (or recover), append history."""
    started = utc_now()
    ctx = RunContext()
    history = history_path or (events_dir / HISTORY_NAME)
    try:
        if not events_dir.is_dir():
            raise RuntimeError(
                f"Missing event batch directory: {events_dir}. "
                "Run ./pipelines/replay/run_split_order_outcome.sh first."
            )
        with (events_dir / "run_once.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(
                    "A run-once job is already active for this schedule."
                ) from exc
            outcome = run_locked(
                events_dir,
                incoming_dir,
                env_file,
                resume=resume,
                ctx=ctx,
            )
        record = history_record(
            status=outcome["status"], ctx=ctx, started_at=started
        )
        append_history(history, record)
        print(f"[history] wrote {history}", flush=True)
        return record
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        record = history_record(
            status="failed", ctx=ctx, started_at=started, error=str(exc)
        )
        append_history(history, record)
        print(f"[history] wrote {history}", flush=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events-dir", type=Path, default=BATCHES / "events" / "clean")
    parser.add_argument(
        "--incoming-dir", type=Path, default=BATCHES / "incoming" / "clean"
    )
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument(
        "--history",
        type=Path,
        default=None,
        help="JSONL run history path (default: <events-dir>/run_history.jsonl)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Optional; pending batches recover automatically on a normal run",
    )
    args = parser.parse_args()
    events_dir = args.events_dir.resolve()
    try:
        execute_run(
            events_dir,
            args.incoming_dir.resolve(),
            args.env_file.resolve(),
            resume=args.resume,
            history_path=args.history.resolve() if args.history else None,
        )
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"Run once failed: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "Interrupted. Pending work will recover on the next run "
            "with the same options.",
            file=sys.stderr,
        )
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
