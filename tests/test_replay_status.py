"""Replay status reads the checkpoint and the next schedule step."""

import json
import tempfile
import unittest
from pathlib import Path

from backend.app.replay import ReplayInvalid, fetch_replay


def write_schedule(events: Path, steps: list[dict]) -> None:
    (events / "release_schedule.json").write_text(
        json.dumps({"steps": steps}),
        encoding="utf-8",
    )


def step(seq: int, event_type: str) -> dict:
    return {
        "release_seq": seq,
        "batch_id": f"batch_{seq}",
        "event_type": event_type,
        "row_count": 10,
        "watermark_after": f"2024-01-0{seq}T00:00:00",
    }


class ReplayStatusTest(unittest.TestCase):
    def test_missing_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            status = fetch_replay(Path(tmp))
        self.assertEqual(status["status"], "missing")
        self.assertIsNone(status["next_batch"])
        self.assertNotIn("events_dir", status)

    def test_next_step_follows_the_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            write_schedule(events, [step(1, "order"), step(2, "shipping_outcome")])
            (events / "checkpoint.json").write_text(
                json.dumps(
                    {
                        "profile": "clean",
                        "status": "ready",
                        "last_release_seq": 1,
                        "last_batch_id": "batch_1",
                        "watermark": "2024-01-01T00:00:00",
                        "total_steps": 2,
                        "released_count": 1,
                        "updated_at": "2026-12-18T00:00:00Z",
                        "events_dir": "/secret/path",
                    }
                ),
                encoding="utf-8",
            )
            status = fetch_replay(events)
        self.assertEqual(status["released_count"], 1)
        self.assertEqual(status["next_batch"]["batch_id"], "batch_2")
        self.assertEqual(status["next_batch"]["event_type"], "shipping_outcome")
        self.assertNotIn("events_dir", status)
        self.assertNotIn("/secret/path", json.dumps(status))

    def test_finished_schedule_has_no_next_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            write_schedule(events, [step(1, "order")])
            (events / "checkpoint.json").write_text(
                json.dumps(
                    {
                        "profile": "clean",
                        "status": "ready",
                        "last_release_seq": 1,
                        "last_batch_id": "batch_1",
                        "watermark": "2024-01-01T00:00:00",
                        "total_steps": 1,
                        "released_count": 1,
                        "updated_at": "2026-12-18T00:00:00Z",
                    }
                ),
                encoding="utf-8",
            )
            status = fetch_replay(events)
        self.assertIsNone(status["next_batch"])

    def test_invalid_checkpoint_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            (events / "checkpoint.json").write_text("{", encoding="utf-8")
            with self.assertRaises(ReplayInvalid):
                fetch_replay(events)


if __name__ == "__main__":
    unittest.main()
