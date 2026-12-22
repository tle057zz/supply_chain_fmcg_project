"""Schedule ticks + durable run history."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestration import run_once, schedule
from pipelines.ingestion.ingest_bronze_batch import KNOWN_SCHEMAS
from pipelines.replay.replay_checkpoint import sha256_file


ORDER_DATE = "2024-01-01T10:00:00"
SHIPPING_DATE = "2024-01-04T10:00:00"


def write_replay(events: Path) -> None:
    events.mkdir()
    order = {
        "order_item_id": "1", "order_id": "10", "order_date": ORDER_DATE,
        "order_item_quantity": "2", "order_item_total": "15.00",
        "order_profit_per_order": "3.00", "shipping_mode": "Standard Class",
        "days_for_shipment_scheduled": "2", "market": "Demo",
        "order_region": "Demo Region", "order_country": "Demo Country",
        "product_card_id": "1", "product_name": "Demo Item",
    }
    outcome = {
        "order_item_id": "1", "order_id": "10", "order_date": ORDER_DATE,
        "shipping_date": SHIPPING_DATE, "days_for_shipment_scheduled": "2",
        "days_for_shipping_real": "3", "shipping_mode": "Standard Class",
        "delivery_status": "Late delivery", "late_delivery_risk": "1",
    }
    steps = []
    for seq, event_type, date, rows in (
        (1, "order", ORDER_DATE, [order]),
        (2, "shipping_outcome", SHIPPING_DATE, [outcome]),
    ):
        batch_id = f"synthetic_{event_type}"
        payload = events / f"{batch_id}.csv"
        schema = KNOWN_SCHEMAS[event_type]
        with payload.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=schema["columns"])
            writer.writeheader()
            writer.writerows(rows)
        step = {
            "release_seq": seq, "batch_id": batch_id, "event_type": event_type,
            "event_time_start": date, "event_time_end": date, "watermark_after": date,
            "row_count": len(rows), "payload_file": payload.name,
        }
        payload.with_suffix(".json").write_text(json.dumps({
            **step, "schema_version": schema["schema_version"],
            "checksum": sha256_file(payload),
        }), encoding="utf-8")
        steps.append(step)
    (events / "release_schedule.json").write_text(
        json.dumps({"steps": steps}), encoding="utf-8"
    )


def read_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class ScheduleHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sciq-sched-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.events = self.root / "events"
        self.incoming = self.root / "incoming"
        self.env = self.root / ".db_env"
        self.history = self.events / run_once.HISTORY_NAME
        write_replay(self.events)
        self.env.write_text("External Database URL: postgresql://unused\n", encoding="utf-8")

    def test_history_records_failure_and_recovery(self):
        real = run_once.run_stage
        calls: list[str] = []

        def gated(name, batch_id, script, *args, ctx=None, **kwargs):
            calls.append(name)
            if name == "release":
                return real(name, batch_id, script, *args, ctx=ctx)
            if name == "bronze" and calls.count("bronze") == 1:
                print(f"[{name}] batch={batch_id}", flush=True)
                if ctx is not None:
                    ctx.stages.append({"name": name, "status": "failed", "exit_code": 1})
                raise RuntimeError("bronze failed for synthetic_order (exit 1).")
            print(f"[{name}] batch={batch_id} (ok)", flush=True)
            if ctx is not None:
                ctx.stages.append({"name": name, "status": "ok"})

        with patch.object(run_once, "run_stage", side_effect=gated):
            with patch.object(run_once, "enrich_metrics", return_value=None):
                with self.assertRaises(RuntimeError):
                    run_once.execute_run(self.events, self.incoming, self.env)
                rows = read_history(self.history)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["status"], "failed")
                self.assertEqual(rows[0]["batch_id"], "synthetic_order")
                self.assertEqual(rows[0]["stages"][-1]["name"], "bronze")
                self.assertEqual(rows[0]["stages"][-1]["status"], "failed")

                record = run_once.execute_run(self.events, self.incoming, self.env)
                self.assertEqual(record["status"], "ok")
                self.assertTrue(record["recovered"])
                self.assertEqual(record["release_seq"], 1)
                rows = read_history(self.history)
                self.assertEqual(len(rows), 2)
                self.assertEqual(rows[1]["status"], "ok")
                self.assertEqual(
                    [s["name"] for s in rows[1]["stages"]],
                    [
                        "release",
                        "bronze",
                        "silver",
                        "gold",
                        "reconcile:pipeline",
                        "reconcile:freshness",
                        "anomaly",
                        "recommendations",
                    ],
                )
                self.assertEqual(rows[1]["stages"][0]["status"], "skipped")

    def test_schedule_two_ticks_advance_watermark(self):
        real = run_once.run_stage

        def pass_through(name, batch_id, script, *args, ctx=None, **kwargs):
            if name == "release":
                return real(name, batch_id, script, *args, ctx=ctx)
            print(f"[{name}] batch={batch_id} (ok)", flush=True)
            if ctx is not None:
                ctx.stages.append({"name": name, "status": "ok"})

        argv = [
            "schedule",
            "--events-dir", str(self.events),
            "--incoming-dir", str(self.incoming),
            "--env-file", str(self.env),
            "--interval-seconds", "0.01",
            "--ticks", "2",
        ]
        with patch.object(run_once, "run_stage", side_effect=pass_through):
            with patch.object(run_once, "enrich_metrics", return_value=None):
                with patch.object(sys, "argv", argv):
                    code = schedule.main()
        self.assertEqual(code, 0)
        cp = json.loads((self.events / "checkpoint.json").read_text(encoding="utf-8"))
        self.assertEqual(cp["last_release_seq"], 2)
        self.assertEqual(cp["watermark"], SHIPPING_DATE)
        rows = read_history(self.history)
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["batch_id"] for r in rows], [
            "synthetic_order", "synthetic_shipping_outcome",
        ])
        self.assertTrue(all(r["status"] == "ok" for r in rows))


if __name__ == "__main__":
    unittest.main()
