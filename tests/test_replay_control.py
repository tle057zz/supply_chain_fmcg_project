"""Demo reset clears local replay state and leaves seed tables out of the wipe list."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.replay import fetch_replay
from backend.app.replay_control import (
    REPLAY_TABLES,
    SEED_TABLES,
    ReplayControlError,
    ReplayControlInvalid,
    inject_until,
    reset_local_replay,
)


def write_schedule(events: Path, count: int) -> None:
    steps = []
    for seq in range(1, count + 1):
        steps.append(
            {
                "release_seq": seq,
                "batch_id": f"batch_{seq}",
                "event_type": "order" if seq % 2 else "shipping_outcome",
                "row_count": 10,
                "payload_file": f"batches/batch_{seq}.csv",
                "watermark_after": f"2024-01-0{seq}T00:00:00",
            }
        )
    (events / "release_schedule.json").write_text(
        json.dumps({"steps": steps}),
        encoding="utf-8",
    )


class ReplayControlTest(unittest.TestCase):
    def test_seed_tables_are_not_in_the_replay_wipe(self):
        for table in SEED_TABLES:
            self.assertNotIn(table, REPLAY_TABLES)
        self.assertIn("bronze.order_events", REPLAY_TABLES)
        self.assertIn("gold.business_alerts", REPLAY_TABLES)
        self.assertIn("gold.ai_recommendations", REPLAY_TABLES)
        self.assertIn("gold.chart_publish", REPLAY_TABLES)
        self.assertIn("gold.chart_by_market_mode", REPLAY_TABLES)

    def test_local_reset_returns_checkpoint_to_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events = root / "events"
            incoming = root / "incoming"
            events.mkdir()
            incoming.mkdir()
            write_schedule(events, 3)
            (events / "checkpoint.json").write_text(
                json.dumps(
                    {
                        "schema_version": "replay_checkpoint_v0",
                        "profile": "anomaly_delay_spike",
                        "schedule_path": str(events / "release_schedule.json"),
                        "events_dir": str(events),
                        "incoming_dir": str(incoming),
                        "last_release_seq": 2,
                        "last_batch_id": "batch_2",
                        "watermark": "2024-01-02T00:00:00",
                        "total_steps": 3,
                        "released_count": 2,
                        "status": "ready",
                        "updated_at": "2026-12-19T00:00:00Z",
                        "notes": "demo",
                    }
                ),
                encoding="utf-8",
            )
            (events / "run_once_pending.json").write_text("{}", encoding="utf-8")
            (events / "run_history.jsonl").write_text("{}\n", encoding="utf-8")
            (incoming / "batch_2.csv").write_text("x\n", encoding="utf-8")

            reset_local_replay(events, incoming)
            status = fetch_replay(events)

            self.assertEqual(status["last_release_seq"], 0)
            self.assertEqual(status["released_count"], 0)
            self.assertEqual(status["next_batch"]["batch_id"], "batch_1")
            self.assertFalse((events / "run_once_pending.json").exists())
            self.assertEqual((events / "run_history.jsonl").read_text(encoding="utf-8"), "")
            self.assertEqual(list(incoming.iterdir()), [])

    def test_local_reset_requires_a_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events = root / "events"
            incoming = root / "incoming"
            events.mkdir()
            incoming.mkdir()
            with self.assertRaises(ReplayControlError):
                reset_local_replay(events, incoming)

    def test_reset_demo_clears_warehouse_before_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events = root / "anomaly_delay_spike"
            incoming = root / "incoming" / "anomaly_delay_spike"
            events.mkdir()
            incoming.mkdir(parents=True)
            write_schedule(events, 1)
            calls: list[str] = []

            def fake_clear() -> dict[str, int]:
                calls.append("warehouse")
                return {}

            def fake_local(events_dir: Path, incoming_dir: Path) -> None:
                calls.append("local")
                reset_local_replay(events_dir, incoming_dir)

            with (
                patch("backend.app.replay_control.replay_dirs", return_value=(events, incoming)),
                patch("backend.app.replay_control.clear_replay_warehouse", side_effect=fake_clear),
                patch("backend.app.replay_control.reset_local_replay", side_effect=fake_local),
            ):
                from backend.app.replay_control import reset_demo

                result = reset_demo()

            self.assertEqual(calls, ["warehouse", "local"])
            self.assertEqual(result["action"], "reset")
            self.assertEqual(result["replay"]["released_count"], 0)

    def test_inject_until_requires_a_higher_batch_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events = root / "anomaly_delay_spike"
            incoming = root / "incoming" / "anomaly_delay_spike"
            events.mkdir()
            incoming.mkdir(parents=True)
            write_schedule(events, 3)
            (events / "checkpoint.json").write_text(
                json.dumps(
                    {
                        "schema_version": "replay_checkpoint_v0",
                        "profile": "anomaly_delay_spike",
                        "schedule_path": str(events / "release_schedule.json"),
                        "events_dir": str(events),
                        "incoming_dir": str(incoming),
                        "last_release_seq": 2,
                        "last_batch_id": "batch_2",
                        "watermark": "2024-01-02T00:00:00",
                        "total_steps": 3,
                        "released_count": 2,
                        "status": "ready",
                        "updated_at": "2026-12-19T00:00:00Z",
                        "notes": "demo",
                    }
                ),
                encoding="utf-8",
            )
            with patch(
                "backend.app.replay_control.replay_dirs",
                return_value=(events, incoming),
            ):
                with self.assertRaisesRegex(
                    ReplayControlInvalid,
                    "higher than the number of injected batches \\(2\\)",
                ):
                    inject_until(2)
                with self.assertRaisesRegex(
                    ReplayControlInvalid,
                    "cannot be higher than the total batches \\(3\\)",
                ):
                    inject_until(4)


if __name__ == "__main__":
    unittest.main()
