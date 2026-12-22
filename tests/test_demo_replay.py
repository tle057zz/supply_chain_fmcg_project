"""Demo replay prepare aligns the anomaly checkpoint to the warehouse prefix."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestration import demo_replay
from pipelines.replay.replay_checkpoint import load_checkpoint


SPIKE_BATCH_ID = "transactions_shipping_outcome_2015-02-02_0006"


def write_profile(events: Path, steps_spec: list[tuple[int, str, str]]) -> None:
    batch_dir = events / "batches"
    batch_dir.mkdir(parents=True)
    steps = []
    for seq, batch_id, checksum in steps_spec:
        (batch_dir / f"{batch_id}.json").write_text(
            json.dumps({"batch_id": batch_id, "checksum": checksum}),
            encoding="utf-8",
        )
        steps.append(
            {
                "release_seq": seq,
                "batch_id": batch_id,
                "event_type": "order" if seq % 2 else "shipping_outcome",
                "row_count": 10,
                "watermark_after": f"2015-01-{min(seq, 28):02d}T00:00:00",
            }
        )
    (events / "release_schedule.json").write_text(
        json.dumps({"steps": steps, "replay_profile": events.name}),
        encoding="utf-8",
    )


def demo_steps() -> list[tuple[int, str, str]]:
    steps = [
        (1, "order_0001", "sha256:aaa"),
        (2, "outcome_0001", "sha256:bbb"),
        (3, "order_0002", "sha256:ccc"),
    ]
    for seq in range(4, 12):
        steps.append((seq, f"pad_{seq:04d}", f"sha256:pad{seq}"))
    steps.append((12, SPIKE_BATCH_ID, "sha256:spike"))
    return steps


class DemoReplayPrepareTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="sciq-demo-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.clean_events = self.root / "events" / "clean"
        self.demo_events = self.root / "events" / "anomaly_delay_spike"
        prefix = demo_steps()[:3]
        write_profile(self.clean_events, prefix)
        write_profile(self.demo_events, demo_steps())
        (self.clean_events / "checkpoint.json").write_text(
            json.dumps(
                {
                    "schema_version": "replay_checkpoint_v0",
                    "profile": "clean",
                    "schedule_path": str(self.clean_events / "release_schedule.json"),
                    "events_dir": str(self.clean_events),
                    "incoming_dir": str(self.root / "incoming" / "clean"),
                    "last_release_seq": 3,
                    "last_batch_id": "order_0002",
                    "watermark": "2015-01-03T00:00:00",
                    "total_steps": 3,
                    "released_count": 3,
                    "status": "ready",
                    "updated_at": "2026-12-18T10:18:56Z",
                    "notes": "clean",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self.clean_before = (self.clean_events / "checkpoint.json").read_bytes()
        self.ingested = [
            {"batch_id": "order_0001", "checksum": "sha256:aaa", "release_seq": 1},
            {"batch_id": "outcome_0001", "checksum": "sha256:bbb", "release_seq": 2},
            {"batch_id": "order_0002", "checksum": "sha256:ccc", "release_seq": 3},
        ]

    def prepare(self, **kwargs):
        with patch.object(demo_replay, "BATCHES", self.root):
            return demo_replay.prepare_demo_replay(ingested=self.ingested, **kwargs)

    def test_initializes_anomaly_checkpoint_from_warehouse_prefix(self):
        result = self.prepare()
        self.assertEqual(result["action"], "initialized")
        self.assertEqual(result["last_release_seq"], 3)
        self.assertEqual(result["next_release_seq"], 4)
        checkpoint = load_checkpoint(self.demo_events / "checkpoint.json")
        self.assertEqual(checkpoint["profile"], "anomaly_delay_spike")
        self.assertEqual(checkpoint["last_release_seq"], 3)
        self.assertEqual(
            (self.clean_events / "checkpoint.json").read_bytes(), self.clean_before
        )

    def test_second_prepare_leaves_matching_checkpoint_unchanged(self):
        self.prepare()
        first = (self.demo_events / "checkpoint.json").read_bytes()
        result = self.prepare()
        self.assertEqual(result["action"], "unchanged")
        self.assertEqual((self.demo_events / "checkpoint.json").read_bytes(), first)
        self.assertEqual(
            (self.clean_events / "checkpoint.json").read_bytes(), self.clean_before
        )

    def test_checksum_mismatch_does_not_write_checkpoint(self):
        self.ingested[1]["checksum"] = "sha256:other"
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            self.prepare()
        self.assertFalse((self.demo_events / "checkpoint.json").exists())
        self.assertEqual(
            (self.clean_events / "checkpoint.json").read_bytes(), self.clean_before
        )


if __name__ == "__main__":
    unittest.main()
