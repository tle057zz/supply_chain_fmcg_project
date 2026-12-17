"""Verify the manual runner with synthetic order and outcome batches."""

import csv
import fcntl
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import psycopg2

from orchestration import run_once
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
        (1, "order", ORDER_DATE, [order, dict(order, order_item_id="2", order_item_quantity="-1")]),
        (2, "shipping_outcome", SHIPPING_DATE, [
            outcome,
            dict(outcome, order_item_id="3", order_id="11", late_delivery_risk="0",
                 delivery_status="Shipping on time"),
        ]),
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
            **step, "schema_version": schema["schema_version"], "checksum": sha256_file(payload),
        }), encoding="utf-8")
        steps.append(step)
    (events / "release_schedule.json").write_text(json.dumps({"steps": steps}), encoding="utf-8")


class RunOnceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sciq-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.events = self.root / "events"
        self.incoming = self.root / "incoming"
        self.env = self.root / ".db_env"
        write_replay(self.events)
        self.env.touch()

    def checkpoint(self):
        return json.loads((self.events / "checkpoint.json").read_text(encoding="utf-8"))

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [
                sys.executable, "-m", "orchestration.run_once",
                "--events-dir", str(self.events), "--incoming-dir", str(self.incoming),
                "--env-file", str(self.env), *args,
            ],
            cwd=run_once.ROOT, capture_output=True, text=True, timeout=30,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, output)
        return output

    def test_auto_recover_does_not_release_next_after_failed_reconciliation(self):
        stages = []

        def fake_stage(name, batch_id, script, *args, **kwargs):
            stages.append((name, batch_id))
            if name == "release":
                run_stage(name, batch_id, script, *args)
            if name == "reconcile:freshness" and stages.count((name, batch_id)) == 1:
                raise RuntimeError("freshness failed")

        run_stage = run_once.run_stage
        with patch.object(run_once, "run_stage", side_effect=fake_stage):
            with self.assertRaisesRegex(RuntimeError, "freshness failed"):
                run_once.run_locked(self.events, self.incoming, self.env, resume=False)
            self.assertEqual(self.checkpoint()["last_release_seq"], 1)
            self.assertIn("Pending recovery requires", self.cli(
                "--incoming-dir", str(self.root / "another"), expected=1,
            ))
            # Same options, no --resume: finishes the pending batch only.
            run_once.run_locked(self.events, self.incoming, self.env, resume=False)
        self.assertEqual(self.checkpoint()["last_release_seq"], 1)
        self.assertEqual(stages.count(("release", "synthetic_order")), 1)
        self.assertFalse((self.events / run_once.PENDING_NAME).exists())
        self.assertIn("no pending", self.cli("--resume", expected=1))

    def test_failed_release_can_be_retried_without_skipping(self):
        sidecar = self.events / "synthetic_order.json"
        original = sidecar.read_text(encoding="utf-8")
        sidecar.write_text(original.replace("sha256:", "sha256:invalid"), encoding="utf-8")
        self.assertIn("release failed for synthetic_order", self.cli(expected=1))
        self.assertEqual(self.checkpoint()["last_release_seq"], 0)
        sidecar.write_text(original, encoding="utf-8")
        run_stage = run_once.run_stage

        def release_only(name, *args, **kwargs):
            if name == "release":
                run_stage(name, *args)

        with patch.object(run_once, "run_stage", side_effect=release_only):
            # Auto-recover without --resume.
            run_once.run_locked(self.events, self.incoming, self.env, resume=False)
        self.assertEqual(self.checkpoint()["last_release_seq"], 1)

    def test_locked_schedule_does_not_release(self):
        with (self.events / "run_once.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("already active", self.cli(expected=1))
        self.assertFalse((self.events / "checkpoint.json").exists())
        self.assertFalse((self.events / run_once.PENDING_NAME).exists())

    @unittest.skipUnless(os.environ.get("SUPPLYCHAINIQ_TEST_POSTGRES") == "1", "opt-in PostgreSQL test")
    def test_real_pipeline_and_retry(self):
        # A separate cluster with a private Unix socket; never uses repo credentials.
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="sciq-pg-") as pg_tmp:
            data = str(Path(pg_tmp) / "db")
            subprocess.run(
                ["initdb", "-D", data, "--auth=trust", "--no-locale", "-E", "UTF8", "-U", "runner"],
                check=True, stdout=subprocess.DEVNULL, timeout=30,
            )
            pg_ctl = ["pg_ctl", "-D", data]
            try:
                subprocess.run(
                    [*pg_ctl, "-l", f"{pg_tmp}/pg.log", "-o",
                     f"-F -k {shlex.quote(pg_tmp)} -c listen_addresses=", "-w", "start"],
                    check=True, stdout=subprocess.DEVNULL, timeout=30,
                )
                self.check_real_pipeline(pg_tmp)
            finally:
                subprocess.run(
                    [*pg_ctl, "-m", "immediate", "-w", "stop"],
                    capture_output=True, text=True, timeout=15,
                )

    def check_real_pipeline(self, socket_dir):
        query = urlencode({"host": socket_dir, "sslmode": "disable"})
        dsn = f"postgresql://runner@localhost/postgres?{query}"
        self.env.write_text(f"External Database URL: {dsn}\n", encoding="utf-8")
        conn = psycopg2.connect(dsn)
        try:
            conn.autocommit = True
            with conn.cursor() as cur:
                self.assertIn("Reconciled batch=synthetic_order release_seq=1", self.cli())
                self.assertEqual(self.checkpoint()["watermark"], ORDER_DATE)
                cur.execute("SELECT snapshot_at, orders, units, outcome_count FROM gold.current_snapshot")
                first_snapshot, orders, units, outcomes = cur.fetchone()
                self.assertEqual((orders, units, outcomes), (1, 2, 0))
                cur.execute("SELECT accepted_count, quarantined_count FROM silver.publish_batches")
                self.assertEqual(cur.fetchall(), [(1, 1)])
                cur.execute("""
                    CREATE FUNCTION silver.fail_test() RETURNS trigger LANGUAGE plpgsql
                    AS $$ BEGIN RAISE EXCEPTION 'forced stage failure'; END; $$;
                    CREATE TRIGGER fail_test BEFORE INSERT ON silver.shipping_outcomes
                    FOR EACH ROW EXECUTE FUNCTION silver.fail_test()
                """)
                self.assertIn("silver failed for synthetic_shipping_outcome", self.cli(expected=1))
                self.assertEqual(self.checkpoint()["last_release_seq"], 2)
                cur.execute("SELECT snapshot_at, outcome_count FROM gold.current_snapshot")
                self.assertEqual(cur.fetchone(), (first_snapshot, 0))
                cur.execute("DROP TRIGGER fail_test ON silver.shipping_outcomes")
                output = self.cli()  # auto-recover pending shipping_outcome
                self.assertIn("[recover] finishing pending", output)
                self.assertIn("already released", output)
                self.assertIn("Reconciled batch=synthetic_shipping_outcome release_seq=2", output)
                self.assertEqual(self.checkpoint()["watermark"], SHIPPING_DATE)
                cur.execute("SELECT snapshot_at, orders, outcome_count, late_count FROM gold.current_snapshot")
                snapshot, orders, outcomes, late = cur.fetchone()
                self.assertGreater(snapshot, first_snapshot)
                self.assertEqual((orders, outcomes, late), (1, 2, 1))
                cur.execute("""
                    SELECT market, orders, outcome_count, late_count
                    FROM gold.kpi_by_market_mode ORDER BY market
                """)
                self.assertEqual(cur.fetchall(), [("Demo", 1, 1, 1), ("UNKNOWN", 0, 1, 0)])
                cur.execute("SELECT count(*) FROM bronze.shipping_outcomes")
                self.assertEqual(cur.fetchone(), (2,))
                self.assertIn("no batch released", self.cli())
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
