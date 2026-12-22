"""Demo path ticks to the spike and confirms the stored incident."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestration import demo_path
from orchestration.demo_replay import SPIKE_BATCH_ID, SPIKE_RELEASE_SEQ


def write_checkpoint(path: Path, seq: int, batch_id: str) -> None:
    path.write_text(
        json.dumps(
            {
                "schema_version": "replay_checkpoint_v0",
                "profile": "anomaly_delay_spike",
                "last_release_seq": seq,
                "last_batch_id": batch_id,
                "watermark": "2015-01-24T10:18:00",
                "total_steps": 362,
                "released_count": seq,
                "status": "ready",
            }
        )
        + "\n",
        encoding="utf-8",
    )


class DemoPathTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="sciq-path-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = self.root / "events" / "anomaly_delay_spike"
        self.incoming = self.root / "incoming" / "anomaly_delay_spike"
        self.clean = self.root / "events" / "clean"
        self.events.mkdir(parents=True)
        self.incoming.mkdir(parents=True)
        self.clean.mkdir(parents=True)
        write_checkpoint(self.events / "checkpoint.json", 7, "order_0007")
        (self.clean / "checkpoint.json").write_text('{"last_release_seq": 7}\n', encoding="utf-8")
        self.clean_before = (self.clean / "checkpoint.json").read_bytes()
        self.env = self.root / ".db_env"
        self.env.write_text("External Database URL: postgresql://example\n", encoding="utf-8")

    def incident(self) -> dict:
        return {
            "snapshot_at": "2026-12-19T00:00:00Z",
            "alerts": [
                {"alert_id": 1, "scope": "overall", "batch_id": SPIKE_BATCH_ID},
                {
                    "alert_id": 2,
                    "scope": "shipping_mode:Standard Class",
                    "batch_id": SPIKE_BATCH_ID,
                },
            ],
            "recommendations": [
                {
                    "recommendation_id": 11,
                    "alert_id": 1,
                    "scope": "overall",
                    "status": "pending_review",
                },
                {
                    "recommendation_id": 12,
                    "alert_id": 2,
                    "scope": "shipping_mode:Standard Class",
                    "status": "pending_review",
                },
            ],
        }

    def test_ticks_from_seven_to_the_spike_and_stops(self) -> None:
        calls: list[int] = []

        def execute(events_dir, incoming_dir, env_file, history_path=None):
            seq = demo_path.checkpoint_seq(events_dir) + 1
            calls.append(seq)
            write_checkpoint(events_dir / "checkpoint.json", seq, f"batch_{seq}")
            return {"status": "ok", "release_seq": seq}

        recovered = {"called": False}

        def recover() -> None:
            recovered["called"] = True

        with patch.object(demo_path, "events_dir_for", side_effect=lambda profile: self.clean if profile == "clean" else self.events):
            result = demo_path.run_demo_path(
                env_file=self.env,
                events_dir=self.events,
                incoming_dir=self.incoming,
                skip_recovery=False,
                api_url=None,
                prepare=lambda env_file: {"action": "unchanged"},
                execute=execute,
                load_incident=lambda env_file: self.incident(),
                recover=recover,
            )
        self.assertEqual(calls, [8, 9, 10, 11, 12])
        self.assertEqual(result["ticks"], 5)
        self.assertEqual(result["last_release_seq"], SPIKE_RELEASE_SEQ)
        self.assertTrue(recovered["called"])
        self.assertEqual((self.clean / "checkpoint.json").read_bytes(), self.clean_before)

    def test_already_at_spike_does_not_tick(self) -> None:
        write_checkpoint(self.events / "checkpoint.json", 12, SPIKE_BATCH_ID)
        calls: list[int] = []

        def execute(*args, **kwargs):
            calls.append(1)
            return {"status": "ok"}

        with patch.object(demo_path, "events_dir_for", side_effect=lambda profile: self.clean if profile == "clean" else self.events):
            result = demo_path.run_demo_path(
                env_file=self.env,
                events_dir=self.events,
                incoming_dir=self.incoming,
                skip_recovery=True,
                api_url=None,
                prepare=lambda env_file: {"action": "unchanged"},
                execute=execute,
                load_incident=lambda env_file: self.incident(),
                recover=lambda: None,
            )
        self.assertEqual(calls, [])
        self.assertEqual(result["ticks"], 0)
        self.assertFalse(result["recovery_checked"])

    def test_missing_recommendation_fails_confirm(self) -> None:
        write_checkpoint(self.events / "checkpoint.json", 12, SPIKE_BATCH_ID)
        incident = self.incident()
        incident["recommendations"] = incident["recommendations"][:1]
        with patch.object(demo_path, "events_dir_for", side_effect=lambda profile: self.clean if profile == "clean" else self.events):
            with self.assertRaisesRegex(RuntimeError, "Recommendations missing"):
                demo_path.run_demo_path(
                    env_file=self.env,
                    events_dir=self.events,
                    incoming_dir=self.incoming,
                    skip_recovery=True,
                    api_url=None,
                    prepare=lambda env_file: {"action": "unchanged"},
                    execute=lambda *args, **kwargs: {"status": "ok"},
                    load_incident=lambda env_file: incident,
                    recover=lambda: None,
                )


if __name__ == "__main__":
    unittest.main()
