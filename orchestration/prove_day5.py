"""Day 5.4 proof: two unattended schedule ticks, then fail/recover on the next tick.

Uses a disposable local PostgreSQL cluster and synthetic batches only.
Never reads repo Render credentials or advances the demo checkpoint.
"""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import psycopg2
from psycopg2.extras import RealDictCursor

from orchestration import run_once, schedule
from pipelines.ingestion.ingest_bronze_batch import KNOWN_SCHEMAS
from pipelines.replay.replay_checkpoint import sha256_file

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_DIR = ROOT / "reports" / "day5" / "runs"

T0 = "2024-01-01T10:00:00"
T1 = "2024-01-04T10:00:00"
T2 = "2024-01-07T10:00:00"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_batch(
    events: Path,
    *,
    seq: int,
    batch_id: str,
    event_type: str,
    date: str,
    rows: list[dict[str, str]],
) -> dict[str, Any]:
    schema = KNOWN_SCHEMAS[event_type]
    payload = events / f"{batch_id}.csv"
    with payload.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=schema["columns"])
        writer.writeheader()
        writer.writerows(rows)
    step = {
        "release_seq": seq,
        "batch_id": batch_id,
        "event_type": event_type,
        "event_time_start": date,
        "event_time_end": date,
        "watermark_after": date,
        "row_count": len(rows),
        "payload_file": payload.name,
    }
    payload.with_suffix(".json").write_text(
        json.dumps(
            {
                **step,
                "schema_version": schema["schema_version"],
                "checksum": sha256_file(payload),
            }
        ),
        encoding="utf-8",
    )
    return step


def write_replay(events: Path) -> None:
    events.mkdir(parents=True)
    order_a = {
        "order_item_id": "1",
        "order_id": "10",
        "order_date": T0,
        "order_item_quantity": "2",
        "order_item_total": "15.00",
        "order_profit_per_order": "3.00",
        "shipping_mode": "Standard Class",
        "days_for_shipment_scheduled": "2",
        "market": "Demo",
        "order_region": "Demo Region",
        "order_country": "Demo Country",
        "product_card_id": "1",
        "product_name": "Demo Item",
    }
    outcome = {
        "order_item_id": "1",
        "order_id": "10",
        "order_date": T0,
        "shipping_date": T1,
        "days_for_shipment_scheduled": "2",
        "days_for_shipping_real": "3",
        "shipping_mode": "Standard Class",
        "delivery_status": "Late delivery",
        "late_delivery_risk": "1",
    }
    order_b = dict(order_a, order_item_id="2", order_id="20", order_date=T2)
    steps = [
        write_batch(
            events,
            seq=1,
            batch_id="synthetic_order",
            event_type="order",
            date=T0,
            rows=[order_a],
        ),
        write_batch(
            events,
            seq=2,
            batch_id="synthetic_shipping_outcome",
            event_type="shipping_outcome",
            date=T1,
            rows=[outcome],
        ),
        write_batch(
            events,
            seq=3,
            batch_id="synthetic_order_b",
            event_type="order",
            date=T2,
            rows=[order_b],
        ),
    ]
    (events / "release_schedule.json").write_text(
        json.dumps({"steps": steps}), encoding="utf-8"
    )


def read_history(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def checkpoint(events: Path) -> dict[str, Any]:
    return json.loads((events / "checkpoint.json").read_text(encoding="utf-8"))


def run_schedule_ticks(
    *,
    events: Path,
    incoming: Path,
    env: Path,
    history: Path,
    ticks: int,
    interval: float = 0.05,
) -> int:
    argv = [
        "schedule",
        "--events-dir",
        str(events),
        "--incoming-dir",
        str(incoming),
        "--env-file",
        str(env),
        "--history",
        str(history),
        "--interval-seconds",
        str(interval),
        "--ticks",
        str(ticks),
    ]
    old = sys.argv
    try:
        sys.argv = argv
        return int(schedule.main())
    finally:
        sys.argv = old


def start_postgres(pg_tmp: Path) -> str:
    data = pg_tmp / "db"
    subprocess.run(
        [
            "initdb",
            "-D",
            str(data),
            "--auth=trust",
            "--no-locale",
            "-E",
            "UTF8",
            "-U",
            "runner",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=30,
    )
    subprocess.run(
        [
            "pg_ctl",
            "-D",
            str(data),
            "-l",
            str(pg_tmp / "pg.log"),
            "-o",
            f"-F -k {shlex.quote(str(pg_tmp))} -c listen_addresses=",
            "-w",
            "start",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=30,
    )
    query = urlencode({"host": str(pg_tmp), "sslmode": "disable"})
    return f"postgresql://runner@localhost/postgres?{query}"


def stop_postgres(pg_tmp: Path) -> None:
    subprocess.run(
        ["pg_ctl", "-D", str(pg_tmp / "db"), "-m", "immediate", "-w", "stop"],
        capture_output=True,
        text=True,
        timeout=15,
    )


def fetch_snapshot(dsn: str) -> dict[str, Any] | None:
    with psycopg2.connect(dsn) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT snapshot_at, orders, units, outcome_count, late_count,
                   late_shipping_rate, market_mode_slices
            FROM gold.current_snapshot
            """
        )
        row = cur.fetchone()
        return dict(row) if row else None


def bronze_order_count(dsn: str, batch_id: str) -> int:
    with psycopg2.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT count(*)::bigint FROM bronze.order_events WHERE batch_id = %s",
            (batch_id,),
        )
        return int(cur.fetchone()[0])


def install_silver_fail_trigger(dsn: str) -> None:
    with psycopg2.connect(dsn) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE OR REPLACE FUNCTION silver.fail_proof() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                  RAISE EXCEPTION 'forced stage failure';
                END;
                $$;
                CREATE TRIGGER fail_proof
                  BEFORE INSERT ON silver.order_events
                  FOR EACH ROW EXECUTE FUNCTION silver.fail_proof();
                """
            )


def drop_silver_fail_trigger(dsn: str) -> None:
    with psycopg2.connect(dsn) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("DROP TRIGGER IF EXISTS fail_proof ON silver.order_events")


def assert_true(cond: bool, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def prove(report_dir: Path) -> dict[str, Any]:
    report_dir.mkdir(parents=True, exist_ok=True)
    run_log = report_dir / "day5_proof_run.txt"
    summary_path = report_dir / "day5_proof_summary.json"
    report_md = report_dir / "day5_proof_report.md"

    lines: list[str] = []
    summary: dict[str, Any] = {
        "task": "5.4",
        "title": "Schedule proof: unattended ticks + fail/recover",
        "built_at": utc_now(),
        "ok": False,
        "parts": {},
    }

    def log(msg: str = "") -> None:
        print(msg, flush=True)
        lines.append(msg)

    with tempfile.TemporaryDirectory(prefix="sciq-day5-proof-") as tmp:
        root = Path(tmp)
        events = root / "events"
        incoming = root / "incoming"
        env = root / ".db_env"
        history = events / run_once.HISTORY_NAME
        write_replay(events)

        pg_tmp = Path(tempfile.mkdtemp(prefix="sciq-pg-proof-", dir="/tmp"))
        try:
            log("=== Day 5.4 proof starting ===")
            dsn = start_postgres(pg_tmp)
            env.write_text(f"External Database URL: {dsn}\n", encoding="utf-8")
            log(f"Disposable Postgres ready (socket under {pg_tmp})")

            # --- Part A: two unattended ticks ---
            log("\n======== PART A — two unattended schedule ticks ========")
            code_a = run_schedule_ticks(
                events=events,
                incoming=incoming,
                env=env,
                history=history,
                ticks=2,
            )
            assert_true(code_a == 0, f"Part A schedule exit={code_a}")
            cp_a = checkpoint(events)
            snap_a = fetch_snapshot(dsn)
            hist_a = read_history(history)
            log(f"checkpoint: seq={cp_a['last_release_seq']} batch={cp_a['last_batch_id']} watermark={cp_a['watermark']}")
            log(f"gold snapshot: {snap_a}")
            log(f"history rows after A: {len(hist_a)}")
            assert_true(cp_a["last_release_seq"] == 2, "watermark did not reach seq 2")
            assert_true(cp_a["watermark"] == T1, "unexpected watermark after part A")
            assert_true(snap_a is not None, "gold.current_snapshot missing after part A")
            assert_true(int(snap_a["orders"]) == 1, "expected 1 order after part A")
            assert_true(int(snap_a["outcome_count"]) == 1, "expected 1 outcome after part A")
            assert_true(int(snap_a["late_count"]) == 1, "expected 1 late outcome after part A")
            assert_true(len(hist_a) == 2, "expected 2 history rows after part A")
            assert_true(all(r["status"] == "ok" for r in hist_a), "part A history not all ok")
            assert_true(
                [r["batch_id"] for r in hist_a]
                == ["synthetic_order", "synthetic_shipping_outcome"],
                "unexpected batch order in part A history",
            )
            summary["parts"]["A_two_ticks"] = {
                "ok": True,
                "checkpoint": {
                    "last_release_seq": cp_a["last_release_seq"],
                    "last_batch_id": cp_a["last_batch_id"],
                    "watermark": cp_a["watermark"],
                },
                "gold": {
                    "snapshot_at": snap_a["snapshot_at"].isoformat(),
                    "orders": int(snap_a["orders"]),
                    "units": int(snap_a["units"]),
                    "outcome_count": int(snap_a["outcome_count"]),
                    "late_count": int(snap_a["late_count"]),
                },
                "history_statuses": [r["status"] for r in hist_a],
            }
            log("PART A PASS")

            # --- Part B: fail mid-pipeline, recover on next tick ---
            log("\n======== PART B — fail after release, recover next tick ========")
            install_silver_fail_trigger(dsn)
            log("Installed Silver BEFORE INSERT fail trigger on silver.order_events")
            code_fail = run_schedule_ticks(
                events=events,
                incoming=incoming,
                env=env,
                history=history,
                ticks=1,
            )
            assert_true(code_fail == 1, f"expected failed tick exit 1, got {code_fail}")
            pending = events / run_once.PENDING_NAME
            assert_true(pending.exists(), "pending marker missing after failed tick")
            pending_payload = json.loads(pending.read_text(encoding="utf-8"))
            assert_true(
                pending_payload["batch_id"] == "synthetic_order_b",
                "pending batch is not synthetic_order_b",
            )
            cp_fail = checkpoint(events)
            assert_true(
                cp_fail["last_release_seq"] == 3,
                "release should have advanced before Silver failed",
            )
            snap_fail = fetch_snapshot(dsn)
            assert_true(
                snap_fail is not None
                and snap_fail["snapshot_at"] == snap_a["snapshot_at"],
                "Gold should be unchanged while pending",
            )
            bronze_during_fail = bronze_order_count(dsn, "synthetic_order_b")
            assert_true(
                bronze_during_fail == 1,
                "Bronze should hold the released batch once",
            )
            hist_fail = read_history(history)
            assert_true(hist_fail[-1]["status"] == "failed", "last history not failed")
            assert_true(
                hist_fail[-1]["batch_id"] == "synthetic_order_b",
                "failed history batch mismatch",
            )
            log(
                f"after fail: seq={cp_fail['last_release_seq']} pending={pending.exists()} "
                f"bronze_rows={bronze_during_fail} gold_snapshot_unchanged="
                f"{snap_fail['snapshot_at'] == snap_a['snapshot_at']}"
            )

            drop_silver_fail_trigger(dsn)
            log("Dropped fail trigger; next tick should auto-recover")
            code_ok = run_schedule_ticks(
                events=events,
                incoming=incoming,
                env=env,
                history=history,
                ticks=1,
            )
            assert_true(code_ok == 0, f"recover tick exit={code_ok}")
            assert_true(not pending.exists(), "pending still present after recover")
            cp_ok = checkpoint(events)
            assert_true(cp_ok["last_release_seq"] == 3, "recover advanced past batch 3")
            assert_true(cp_ok["watermark"] == T2, "watermark not at batch 3 end")
            bronze_after = bronze_order_count(dsn, "synthetic_order_b")
            assert_true(
                bronze_after == 1,
                f"duplicate Bronze rows for synthetic_order_b: {bronze_after}",
            )
            snap_ok = fetch_snapshot(dsn)
            assert_true(snap_ok is not None, "missing snapshot after recover")
            assert_true(
                snap_ok["snapshot_at"] > snap_a["snapshot_at"],
                "snapshot_at did not advance after recover",
            )
            assert_true(int(snap_ok["orders"]) == 2, "expected 2 orders after recover")
            assert_true(
                int(snap_ok["outcome_count"]) == 1,
                "outcome count should stay 1 after order-only recover",
            )
            hist_ok = read_history(history)
            assert_true(len(hist_ok) == 4, f"expected 4 history rows, got {len(hist_ok)}")
            assert_true(hist_ok[-1]["status"] == "ok", "recover history not ok")
            assert_true(hist_ok[-1]["recovered"] is True, "recover flag missing")
            assert_true(
                hist_ok[-1]["stages"][0]["status"] == "skipped",
                "release should be skipped on recover",
            )
            summary["parts"]["B_fail_recover"] = {
                "ok": True,
                "failed_batch_id": "synthetic_order_b",
                "bronze_rows_after_recover": bronze_after,
                "gold_before_snapshot_at": snap_a["snapshot_at"].isoformat(),
                "gold_after": {
                    "snapshot_at": snap_ok["snapshot_at"].isoformat(),
                    "orders": int(snap_ok["orders"]),
                    "outcome_count": int(snap_ok["outcome_count"]),
                },
                "history_tail": [
                    {
                        "status": r["status"],
                        "batch_id": r["batch_id"],
                        "recovered": r.get("recovered"),
                        "release_seq": r.get("release_seq"),
                    }
                    for r in hist_ok[-2:]
                ],
            }
            log(
                f"after recover: seq={cp_ok['last_release_seq']} watermark={cp_ok['watermark']} "
                f"orders={snap_ok['orders']} snapshot_at={snap_ok['snapshot_at']}"
            )
            log("PART B PASS")

            summary["ok"] = True
            summary["history_path"] = str(history)
            summary["history"] = hist_ok
            log("\n=== Day 5.4 proof PASS ===")
        finally:
            stop_postgres(pg_tmp)

    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # history objects may include non-JSON types from earlier snapshots; sanitize
    def sanitize(obj: Any) -> Any:
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        if isinstance(obj, dict):
            return {k: sanitize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [sanitize(v) for v in obj]
        return obj

    summary_path.write_text(
        json.dumps(sanitize(summary), indent=2) + "\n", encoding="utf-8"
    )
    report_md.write_text(
        "\n".join(
            [
                "# Day 5.4 — Schedule proof run",
                "",
                f"**Status:** {'PASS' if summary['ok'] else 'FAIL'}  ",
                f"**Built at:** {summary['built_at']}",
                "",
                "## Part A — two unattended ticks",
                "",
                "- Scheduler advanced release_seq 1 → 2 without manual intervention.",
                "- Gold `current_snapshot` showed 1 order and 1 late outcome.",
                "- `run_history.jsonl` recorded two `ok` ticks.",
                "",
                "## Part B — fail after release, recover next tick",
                "",
                "- Forced Silver INSERT failure on `synthetic_order_b` after Bronze load.",
                "- Pending marker retained; Gold snapshot unchanged; Bronze row count = 1.",
                "- Next schedule tick auto-recovered (`recovered=true`, release skipped).",
                "- No duplicate Bronze rows; orders became 2; `snapshot_at` advanced.",
                "",
                "## Artifacts",
                "",
                f"- Run log: `{run_log.relative_to(ROOT)}`",
                f"- Summary: `{summary_path.relative_to(ROOT)}`",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=DEFAULT_REPORT_DIR,
        help="Where to write day5_proof_* artifacts",
    )
    args = parser.parse_args()
    try:
        summary = prove(args.report_dir.resolve())
    except Exception as exc:  # noqa: BLE001 — proof must capture failure evidence
        print(f"Day 5.4 proof FAILED: {exc}", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0 if summary.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
