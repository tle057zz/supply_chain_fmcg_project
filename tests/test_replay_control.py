"""Demo reset clears warehouse replay rows and leaves seed tables out of the wipe list."""

import unittest
from unittest.mock import MagicMock, patch

from backend.app.replay_control import (
    REPLAY_TABLES,
    SEED_TABLES,
    ReplayControlInvalid,
    inject_until,
    reset_demo,
)


READY_REPLAY = {
    "profile": "anomaly_delay_spike",
    "status": "ready",
    "last_release_seq": 0,
    "last_batch_id": None,
    "watermark": None,
    "total_steps": 3,
    "released_count": 0,
    "updated_at": None,
    "next_batch": {
        "release_seq": 1,
        "batch_id": "batch_1",
        "event_type": "order",
        "row_count": 10,
        "watermark_after": "2024-01-01T00:00:00",
    },
}


class ReplayControlTest(unittest.TestCase):
    def test_seed_tables_are_not_in_the_replay_wipe(self):
        for table in SEED_TABLES:
            self.assertNotIn(table, REPLAY_TABLES)
        self.assertIn("bronze.order_events", REPLAY_TABLES)
        self.assertIn("gold.business_alerts", REPLAY_TABLES)
        self.assertIn("gold.ai_recommendations", REPLAY_TABLES)
        self.assertIn("gold.chart_publish", REPLAY_TABLES)
        self.assertIn("gold.chart_by_market_mode", REPLAY_TABLES)
        self.assertIn("gold.chart_daily", REPLAY_TABLES)
        self.assertNotIn("replay.batches", REPLAY_TABLES)
        self.assertNotIn("replay.checkpoint", REPLAY_TABLES)

    def test_reset_demo_clears_warehouse_before_catalog(self):
        calls: list[str] = []
        conn = MagicMock()
        lock = MagicMock()

        def fake_clear() -> dict[str, int]:
            calls.append("warehouse")
            return {}

        def fake_reset(reset_conn, profile: str) -> None:
            self.assertIs(reset_conn, conn)
            self.assertEqual(profile, "anomaly_delay_spike")
            calls.append("catalog")

        with (
            patch("backend.app.replay_control.replay_profile", return_value="anomaly_delay_spike"),
            patch("backend.app.replay_control._with_lock", return_value=(conn, lock)),
            patch("backend.app.replay_control.apply_ddl"),
            patch("backend.app.replay_control.catalog_ready", return_value=True),
            patch("backend.app.replay_control.start_progress"),
            patch("backend.app.replay_control.mark_step_running"),
            patch("backend.app.replay_control.mark_step_done"),
            patch("backend.app.replay_control.finish_progress"),
            patch("backend.app.replay_control.clear_replay_warehouse", side_effect=fake_clear),
            patch("backend.app.replay_control.reset_catalog", side_effect=fake_reset),
            patch("backend.app.replay_control.fetch_replay", return_value=READY_REPLAY),
        ):
            result = reset_demo()

        self.assertEqual(calls, ["warehouse", "catalog"])
        self.assertEqual(result["action"], "reset")
        self.assertEqual(result["replay"]["released_count"], 0)
        lock.release.assert_called_once()
        conn.close.assert_called_once()

    def test_inject_until_requires_a_higher_batch_number(self):
        replay = dict(READY_REPLAY)
        replay["last_release_seq"] = 2
        replay["released_count"] = 2
        replay["next_batch"] = {
            "release_seq": 3,
            "batch_id": "batch_3",
            "event_type": "order",
            "row_count": 10,
            "watermark_after": "2024-01-03T00:00:00",
        }
        with patch("backend.app.replay_control.fetch_replay", return_value=replay):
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
