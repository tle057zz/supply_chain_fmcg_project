"""Decision transitions stay on the stored recommendation and off the fact tables."""

import re
import unittest
from pathlib import Path

from backend.app.decisions import (
    DecisionConflict,
    DecisionInvalid,
    decision_transition,
    task_transition,
)
from pydantic import ValidationError

from backend.app.schemas import DecisionCreate, TaskCreate

ROOT = Path(__file__).resolve().parents[1]


class DecisionTransitionTest(unittest.TestCase):
    def test_pending_can_be_approved_or_rejected(self):
        self.assertEqual(decision_transition("pending_review", "approve"), "approved")
        self.assertEqual(decision_transition("pending_review", "reject"), "rejected")

    def test_a_decided_recommendation_cannot_be_decided_again(self):
        for status in ("approved", "rejected", "assigned"):
            with self.assertRaises(DecisionConflict):
                decision_transition(status, "approve")
            with self.assertRaises(DecisionConflict):
                decision_transition(status, "reject")

    def test_a_task_requires_approval(self):
        self.assertEqual(task_transition("approved"), "assigned")
        with self.assertRaisesRegex(DecisionConflict, "Approve the recommendation"):
            task_transition("pending_review")
        with self.assertRaisesRegex(DecisionConflict, "rejected"):
            task_transition("rejected")
        with self.assertRaisesRegex(DecisionConflict, "already has a task"):
            task_transition("assigned")

    def test_blank_text_is_rejected(self):
        with self.assertRaises(ValidationError):
            DecisionCreate(action="approve", reviewer="  ", rationale="Because the rate moved.")
        with self.assertRaises(ValidationError):
            TaskCreate(
                recommendation_id=1,
                owner="demo-owner",
                due_date="2026-04-01",
                reviewer="demo-reviewer",
                rationale="  ",
            )

    def test_decision_sql_does_not_write_facts(self):
        script = (ROOT / "backend" / "app" / "decisions.py").read_text(encoding="utf-8")
        sql = (ROOT / "pipelines" / "gold" / "007_gold_decisions.sql").read_text(encoding="utf-8")
        self.assertIn("'approved', 'rejected', 'assigned'", sql)
        self.assertIn("gold.decision_history", sql)
        self.assertIn("gold.action_tasks", sql)
        self.assertNotIn("fact_", sql)
        self.assertIsNone(re.search(r"(?i)(insert|update|delete)\s+(into\s+)?gold\.fact_", script))
        self.assertIn("SET status = %s", script)
        self.assertIn("SELECT count(*) FROM {table}", script)


class DecisionInvalidTest(unittest.TestCase):
    def test_blank_label_raises(self):
        from backend.app.decisions import _required_text

        with self.assertRaises(DecisionInvalid):
            _required_text("  ", "Reviewer")


if __name__ == "__main__":
    unittest.main()
