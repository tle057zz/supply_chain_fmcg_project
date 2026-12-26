"""Reset and inject write a readable step progress file."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestration.replay_progress import (
    fail_progress,
    finish_progress,
    mark_step_done,
    mark_step_running,
    read_progress,
    start_progress,
    update_batch_counts,
)


class ReplayProgressTest(unittest.TestCase):
    def test_inject_progress_marks_running_then_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            start_progress(
                events,
                action="next",
                batch_id="batch_1",
                release_seq=1,
                updated_at="2026-12-22T00:00:00Z",
            )
            started = read_progress(events)
            self.assertEqual(started["status"], "running")
            self.assertEqual(started["total_steps"], 8)
            self.assertEqual(started["steps"][0]["status"], "pending")

            mark_step_running(events, "bronze", updated_at="2026-12-22T00:00:01Z")
            running = read_progress(events)
            bronze = next(step for step in running["steps"] if step["name"] == "bronze")
            self.assertEqual(bronze["status"], "running")
            self.assertEqual(running["current_step"], "bronze")

            mark_step_done(events, "bronze", updated_at="2026-12-22T00:00:02Z")
            done = read_progress(events)
            bronze = next(step for step in done["steps"] if step["name"] == "bronze")
            self.assertEqual(bronze["status"], "done")
            self.assertEqual(done["done_count"], 1)

            finish_progress(events, updated_at="2026-12-22T00:00:03Z")
            finished = read_progress(events)
            self.assertEqual(finished["status"], "ok")
            self.assertEqual(finished["done_count"], 8)

    def test_until_progress_tracks_completed_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            start_progress(
                events,
                action="until",
                batch_id="batch_3",
                release_seq=3,
                updated_at="2026-12-22T00:00:00Z",
                target_seq=5,
                batches_completed=0,
                batches_total=3,
            )
            started = read_progress(events)
            self.assertEqual(started["batches_completed"], 0)
            self.assertEqual(started["batches_total"], 3)

            update_batch_counts(
                events,
                batches_completed=1,
                batches_total=3,
                updated_at="2026-12-22T00:00:01Z",
            )
            after_first = read_progress(events)
            self.assertEqual(after_first["batches_completed"], 1)
            self.assertEqual(after_first["batches_total"], 3)
            self.assertEqual(after_first["target_seq"], 5)

            start_progress(
                events,
                action="until",
                batch_id="batch_5",
                release_seq=5,
                updated_at="2026-12-22T00:00:02Z",
                target_seq=5,
                batches_completed=2,
                batches_total=3,
            )
            finish_progress(events, updated_at="2026-12-22T00:00:03Z")
            finished = read_progress(events)
            self.assertEqual(finished["status"], "ok")
            self.assertEqual(finished["batches_completed"], 3)
            self.assertEqual(finished["batches_total"], 3)

    def test_reset_demo_writes_step_progress(self):
        conn = MagicMock()
        lock = MagicMock()
        started: dict[str, str] = {}

        def fake_start(reset_conn, profile, **kwargs):
            started["action"] = kwargs["action"]
            started["profile"] = profile

        with (
            patch("backend.app.replay_control.replay_profile", return_value="anomaly_delay_spike"),
            patch("backend.app.replay_control._with_lock", return_value=(conn, lock)),
            patch("backend.app.replay_control.apply_ddl"),
            patch("backend.app.replay_control.catalog_ready", return_value=True),
            patch("backend.app.replay_control.start_progress", side_effect=fake_start),
            patch("backend.app.replay_control.mark_step_running"),
            patch("backend.app.replay_control.mark_step_done"),
            patch("backend.app.replay_control.finish_progress") as finish,
            patch("backend.app.replay_control.clear_replay_warehouse", return_value={}),
            patch("backend.app.replay_control.reset_catalog"),
            patch(
                "backend.app.replay_control.fetch_replay",
                return_value={
                    "profile": "anomaly_delay_spike",
                    "status": "ready",
                    "last_release_seq": 0,
                    "last_batch_id": None,
                    "watermark": None,
                    "total_steps": 1,
                    "released_count": 0,
                    "updated_at": None,
                    "next_batch": None,
                },
            ),
        ):
            from backend.app.replay_control import reset_demo

            reset_demo()

        self.assertEqual(started["action"], "reset")
        self.assertEqual(started["profile"], "anomaly_delay_spike")
        finish.assert_called_once()

    def test_failed_step_stays_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp)
            start_progress(
                events,
                action="reset",
                updated_at="2026-12-22T00:00:00Z",
            )
            mark_step_running(events, "warehouse", updated_at="2026-12-22T00:00:01Z")
            fail_progress(
                events,
                updated_at="2026-12-22T00:00:02Z",
                error="Warehouse is unavailable.",
            )
            progress = read_progress(events)
            self.assertEqual(progress["status"], "failed")
            self.assertEqual(progress["steps"][0]["status"], "failed")
            self.assertEqual(progress["error"], "Warehouse is unavailable.")


if __name__ == "__main__":
    unittest.main()
