"""Recommendations copy the incident report and stay pending review."""

import re
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from backend.app.incidents import build_incident_report
from backend.app.recommendations import (
    SAVED_ASSUMPTION,
    build_recommendation,
    recommendation_key,
)
from backend.app.schemas import Recommendation, _decimal_json

ROOT = Path(__file__).resolve().parents[1]


def stored_alert() -> dict:
    return {
        "alert_id": 7,
        "detected_at": datetime(2026, 3, 2, 1, 0, tzinfo=timezone.utc),
        "metric": "late_shipping_rate",
        "scope": "shipping_mode:Standard Class",
        "baseline_rate": Decimal("0.40000000"),
        "observed_rate": Decimal("0.70000000"),
        "baseline_outcome_count": 1000,
        "observed_outcome_count": 200,
        "baseline_late_count": 100,
        "observed_late_count": 50,
        "severity": "high",
        "batch_id": "transactions_shipping_outcome_spike",
        "threshold_rule": "observed_minus_baseline_gt_0_15",
        "min_sample_size": 100,
    }


def recommendation_for(scope: str | None = None):
    alert = stored_alert()
    if scope is not None:
        alert["scope"] = scope
    snapshot_at = datetime(2026, 3, 2, tzinfo=timezone.utc)
    return build_recommendation(alert, snapshot_at=snapshot_at, run_id=4)


class RecommendationPersistenceTest(unittest.TestCase):
    def test_reads_are_not_limited_to_the_current_snapshot(self):
        source = (ROOT / "backend" / "app" / "recommendations.py").read_text(encoding="utf-8")
        decisions = (ROOT / "backend" / "app" / "decisions.py").read_text(encoding="utf-8")
        self.assertNotIn("WHERE snapshot_at = %s", source)
        self.assertNotIn("AND snapshot_at = %s", decisions)


class RecommendationTest(unittest.TestCase):
    def test_row_copies_the_incident_report_and_stays_pending(self):
        alert = stored_alert()
        snapshot_at = datetime(2026, 3, 2, tzinfo=timezone.utc)
        report = build_incident_report(alert, snapshot_at=snapshot_at, run_id=4)
        row = recommendation_for()
        self.assertEqual(row["status"], "pending_review")
        self.assertIs(row["requires_human_approval"], True)
        self.assertEqual(row["summary"], report["summary"])
        self.assertEqual(row["hypotheses"], report["hypotheses"])
        self.assertEqual(row["title"], report["title"])
        self.assertEqual(row["severity"], report["severity"])
        self.assertEqual(row["assumptions"][:-1], report["assumptions"])
        self.assertEqual(row["assumptions"][-1], SAVED_ASSUMPTION)
        self.assertIn("does not change shipping, orders, or prices", row["assumptions"][-1])
        evidence = row["evidence"]
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["baseline_rate"], Decimal("0.40000000"))
        self.assertEqual(evidence[0]["observed_rate"], Decimal("0.70000000"))
        self.assertNotEqual(
            evidence[0]["observed_rate"],
            Decimal(alert["observed_late_count"]) / Decimal(alert["observed_outcome_count"]),
        )
        self.assertEqual(evidence[0]["grain"], "shipping_outcome")
        self.assertEqual(evidence[0]["source"], "gold.business_alerts")
        self.assertEqual(evidence[0]["batch_id"], alert["batch_id"])
        self.assertEqual(evidence[0]["threshold_rule"], alert["threshold_rule"])
        self.assertEqual(
            row["recommended_actions"],
            [
                "Review the product categories and regions in the affected batch.",
                "Request fulfilment capacity information for this shipping scope.",
            ],
        )
        self.assertNotIn("grain", report["evidence"])

    def test_same_snapshot_and_scope_share_one_key(self):
        snapshot_at = datetime(2026, 3, 2, tzinfo=timezone.utc)
        first = recommendation_for()
        second = recommendation_for()
        self.assertEqual(
            recommendation_key(first["snapshot_at"], first["scope"]),
            recommendation_key(snapshot_at, "shipping_mode:Standard Class"),
        )
        self.assertEqual(
            recommendation_key(first["snapshot_at"], first["scope"]),
            recommendation_key(second["snapshot_at"], second["scope"]),
        )
        other = recommendation_for(scope="overall")
        self.assertNotEqual(
            recommendation_key(first["snapshot_at"], first["scope"]),
            recommendation_key(other["snapshot_at"], other["scope"]),
        )

    def test_schema_keeps_pending_review_and_copied_rates(self):
        row = recommendation_for()
        row["recommendation_id"] = 1
        row["created_at"] = datetime(2026, 3, 2, 2, 0, tzinfo=timezone.utc)
        payload = Recommendation.model_validate(row).model_dump(mode="json")
        self.assertEqual(payload["status"], "pending_review")
        self.assertIs(payload["requires_human_approval"], True)
        self.assertEqual(payload["evidence"][0]["observed_rate"], "0.7")
        self.assertEqual(payload["evidence"][0]["baseline_rate"], "0.4")
        self.assertEqual(
            payload["evidence"][0]["observed_rate"],
            _decimal_json(Decimal("0.70000000")),
        )
        self.assertTrue(all(item["label"] == "hypothesis" for item in payload["hypotheses"]))

    def test_publish_sql_does_not_write_facts(self):
        sql = (ROOT / "pipelines" / "gold" / "006_gold_recommendations.sql").read_text(
            encoding="utf-8"
        )
        script = (ROOT / "pipelines" / "gold" / "publish_recommendations.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("UNIQUE (snapshot_at, scope)", sql)
        self.assertIn("alert_id bigint NOT NULL UNIQUE", sql)
        self.assertIn("status = 'pending_review'", sql)
        self.assertNotIn("fact_", sql)
        self.assertIn("ON CONFLICT DO NOTHING", script)
        self.assertIsNone(
            re.search(r"(?i)(insert|update|delete)\s+(into\s+)?gold\.fact_", script)
        )


if __name__ == "__main__":
    unittest.main()
