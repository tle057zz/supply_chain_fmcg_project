"""Release and publish one warehouse replay batch.

Reads the next injected=FALSE batch from replay.batches, loads Bronze from
that stored payload, then runs Silver, Gold, reconcile, alerts, and
recommendations. A successful run sets injected=TRUE. Reset sets every
flag back to FALSE.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from backend.app.db import DEFAULT_ENV, WarehouseUnavailable, connect, load_dsn
from orchestration.run_once import RunContext, enrich_metrics, history_record, utc_now
from pipelines.replay.warehouse import (
    ReplayLock,
    apply_ddl,
    append_history,
    clear_pending,
    fail_progress,
    fetch_batch_by_seq,
    fetch_status,
    finish_progress,
    mark_injected,
    mark_step_done,
    mark_step_failed,
    mark_step_running,
    pending_row,
    replay_profile,
    sha256_bytes,
    start_progress,
    tables_ready,
    write_pending,
)

ROOT = Path(__file__).resolve().parents[1]


def run_stage(
    name: str,
    batch_id: str,
    script: str,
    *args: str,
    conn,
    profile: str,
) -> None:
    print(f"[{name}] batch={batch_id}", flush=True)
    mark_step_running(conn, profile, name, updated_at=utc_now())
    try:
        subprocess.run(
            [sys.executable, str(ROOT / script), *args], cwd=ROOT, check=True
        )
    except subprocess.CalledProcessError as exc:
        mark_step_failed(
            conn,
            profile,
            name,
            updated_at=utc_now(),
            error=f"{name} failed for {batch_id} (exit {exc.returncode}).",
        )
        raise RuntimeError(
            f"{name} failed for {batch_id} (exit {exc.returncode}). "
            "Fix the error and rerun with the same options "
            "(pending work recovers automatically)."
        ) from exc
    mark_step_done(conn, profile, name, updated_at=utc_now())


def execute_warehouse_run(
    env_file: Path = DEFAULT_ENV,
    *,
    profile: str | None = None,
    progress_action: str = "next",
    progress_target_seq: int | None = None,
    progress_batches_completed: int = 0,
    progress_batches_total: int = 0,
    complete_progress: bool = True,
) -> dict[str, Any]:
    profile = profile or replay_profile()
    started = utc_now()
    ctx = RunContext()
    dsn = load_dsn(env_file)
    conn = None
    lock_conn = None
    lock = None
    try:
        conn = connect(dsn)
        lock_conn = connect(dsn)
    except Exception as exc:
        if conn is not None:
            conn.close()
        raise WarehouseUnavailable(str(exc)) from exc

    lock = ReplayLock(lock_conn, profile)
    try:
        lock.acquire()
        apply_ddl(conn)
        if not tables_ready(conn):
            raise RuntimeError("Replay batches are not published.")
        status = fetch_status(conn, profile)
        if status["status"] == "missing" or int(status["total_steps"] or 0) <= 0:
            raise RuntimeError("Replay batches are not published.")

        pending = pending_row(conn, profile)
        last_seq = int(status["last_release_seq"] or 0)
        total_steps = int(status["total_steps"] or 0)
        if pending:
            target_seq = int(pending["release_seq"])
            batch_id = str(pending["batch_id"])
            if last_seq not in {target_seq - 1, target_seq}:
                raise RuntimeError("Pending batch does not match the warehouse checkpoint.")
            ctx.recovered = True
            print(
                f"[recover] finishing pending batch={batch_id} release_seq={target_seq}",
                flush=True,
            )
        else:
            if last_seq >= total_steps:
                ctx.release_seq = last_seq
                ctx.batch_id = status.get("last_batch_id")
                ctx.watermark = status.get("watermark")
                record = history_record(status="idle", ctx=ctx, started_at=started)
                append_history(conn, profile, record)
                conn.commit()
                return record
            target_seq = last_seq + 1
            batch = fetch_batch_by_seq(conn, profile, target_seq)
            if batch is None:
                raise RuntimeError(f"Replay batch {target_seq} is missing from the catalog.")
            batch_id = str(batch["batch_id"])

        batch = fetch_batch_by_seq(conn, profile, target_seq)
        if batch is None:
            raise RuntimeError(f"Replay batch {target_seq} is missing from the catalog.")
        if str(batch["batch_id"]) != batch_id:
            raise RuntimeError("Pending batch does not match the warehouse catalog.")
        if sha256_bytes(batch["payload"]) != batch["checksum"]:
            raise RuntimeError(f"Stored payload checksum mismatch for {batch_id}.")
        if not pending and batch["injected"]:
            raise RuntimeError(
                f"Replay batch {batch_id} is already injected. Reset the catalog first."
            )

        ctx.batch_id = batch_id
        ctx.release_seq = target_seq
        start_progress(
            conn,
            profile,
            action=progress_action,
            batch_id=batch_id,
            release_seq=target_seq,
            updated_at=utc_now(),
            target_seq=progress_target_seq,
            batches_completed=progress_batches_completed,
            batches_total=progress_batches_total,
        )
        if not pending:
            write_pending(conn, profile, target_seq, batch_id)
            conn.commit()

        mark_step_running(conn, profile, "release", updated_at=utc_now())
        if last_seq < target_seq:
            mark_step_done(conn, profile, "release", updated_at=utc_now())
            ctx.stages.append({"name": "release", "status": "ok"})
        else:
            mark_step_done(conn, profile, "release", updated_at=utc_now(), skipped=True)
            ctx.stages.append({"name": "release", "status": "skipped"})

        db_args = ("--env-file", str(env_file))
        run_stage(
            "bronze",
            batch_id,
            "pipelines/ingestion/ingest_bronze_batch.py",
            *db_args,
            "--from-replay",
            "--profile",
            profile,
            "--batch-id",
            batch_id,
            conn=conn,
            profile=profile,
        )
        ctx.stages.append({"name": "bronze", "status": "ok"})
        run_stage(
            "silver",
            batch_id,
            "pipelines/silver/build_silver.py",
            *db_args,
            "--batch-id",
            batch_id,
            conn=conn,
            profile=profile,
        )
        ctx.stages.append({"name": "silver", "status": "ok"})
        run_stage(
            "gold",
            batch_id,
            "pipelines/gold/build_gold.py",
            *db_args,
            conn=conn,
            profile=profile,
        )
        ctx.stages.append({"name": "gold", "status": "ok"})
        for scope in ("pipeline", "freshness"):
            run_stage(
                f"reconcile:{scope}",
                batch_id,
                "pipelines/gold/reconcile_gold.py",
                *db_args,
                "--scope",
                scope,
                conn=conn,
                profile=profile,
            )
            ctx.stages.append({"name": f"reconcile:{scope}", "status": "ok"})
        run_stage(
            "anomaly",
            batch_id,
            "pipelines/gold/detect_delay_anomaly.py",
            *db_args,
            conn=conn,
            profile=profile,
        )
        ctx.stages.append({"name": "anomaly", "status": "ok"})
        run_stage(
            "recommendations",
            batch_id,
            "pipelines/gold/publish_recommendations.py",
            *db_args,
            conn=conn,
            profile=profile,
        )
        ctx.stages.append({"name": "recommendations", "status": "ok"})

        mark_injected(conn, profile, batch)
        clear_pending(conn, profile)
        conn.commit()
        ctx.watermark = batch.get("watermark_after")
        enrich_metrics(ctx, env_file)
        if complete_progress:
            finish_progress(conn, profile, updated_at=utc_now())
        record = history_record(status="ok", ctx=ctx, started_at=started)
        append_history(conn, profile, record)
        conn.commit()
        print(f"Reconciled batch={batch_id} release_seq={target_seq}.")
        return record
    except RuntimeError as exc:
        if "already running" in str(exc):
            raise
        try:
            fail_progress(conn, profile, updated_at=utc_now(), error=str(exc))
            record = history_record(
                status="failed", ctx=ctx, started_at=started, error=str(exc)
            )
            append_history(conn, profile, record)
            conn.commit()
        except Exception:
            conn.rollback()
        raise
    except Exception as exc:
        try:
            fail_progress(conn, profile, updated_at=utc_now(), error=str(exc))
            record = history_record(
                status="failed", ctx=ctx, started_at=started, error=str(exc)
            )
            append_history(conn, profile, record)
            conn.commit()
        except Exception:
            conn.rollback()
        raise
    finally:
        if lock is not None:
            lock.release()
        if conn is not None:
            conn.close()
        if lock_conn is not None:
            lock_conn.close()
