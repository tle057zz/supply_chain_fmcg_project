"""Incident reports copy stored alert rates. They do not recompute them."""

import unittest
from datetime import datetime, timezone
from decimal import Decimal

from backend.app.incidents import build_incident_report
from backend.app.schemas import IncidentReport, _decimal_json


def stored_alert() -> dict:
    # Late counts would imply 0.1 and 0.25. The stored rates are different.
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


def report_for(alert: dict | None = None, scope: str | None = None):
    row = stored_alert() if alert is None else alert
    if scope is not None:
        row = dict(row)
        row["scope"] = scope
    snapshot_at = datetime(2026, 3, 2, tzinfo=timezone.utc)
    return build_incident_report(row, snapshot_at=snapshot_at, run_id=4)


class IncidentReportTest(unittest.TestCase):
    def test_rates_are_copied_not_recomputed(self):
        alert = stored_alert()
        report = report_for(alert)
        evidence = report["evidence"]
        self.assertEqual(evidence["baseline_rate"], Decimal("0.40000000"))
        self.assertEqual(evidence["observed_rate"], Decimal("0.70000000"))
        self.assertNotEqual(
            evidence["baseline_rate"],
            Decimal(alert["baseline_late_count"]) / Decimal(alert["baseline_outcome_count"]),
        )
        self.assertNotEqual(
            evidence["observed_rate"],
            Decimal(alert["observed_late_count"]) / Decimal(alert["observed_outcome_count"]),
        )
        self.assertNotIn("0.25", report["summary"])
        self.assertNotIn("0.1", report["summary"])
        self.assertIn(_decimal_json(alert["observed_rate"]), report["summary"])
        self.assertIn(_decimal_json(alert["baseline_rate"]), report["summary"])

    def test_report_cites_the_stored_alert_and_snapshot(self):
        alert = stored_alert()
        report = report_for(alert)
        self.assertEqual(report["report_kind"], "template")
        self.assertEqual(report["alert_id"], 7)
        self.assertEqual(report["run_id"], 4)
        self.assertEqual(report["snapshot_at"], datetime(2026, 3, 2, tzinfo=timezone.utc))
        self.assertEqual(report["severity"], "high")
        evidence = report["evidence"]
        self.assertEqual(evidence["source"], "gold.business_alerts")
        self.assertEqual(evidence["metric"], alert["metric"])
        self.assertEqual(evidence["scope"], alert["scope"])
        self.assertEqual(evidence["baseline_outcome_count"], 1000)
        self.assertEqual(evidence["observed_outcome_count"], 200)
        self.assertEqual(evidence["baseline_late_count"], 100)
        self.assertEqual(evidence["observed_late_count"], 50)
        self.assertEqual(evidence["batch_id"], alert["batch_id"])
        self.assertEqual(evidence["threshold_rule"], alert["threshold_rule"])
        self.assertEqual(evidence["min_sample_size"], 100)
        self.assertIn(alert["batch_id"], report["summary"])
        self.assertIn(alert["threshold_rule"], report["summary"])
        self.assertIn(report["snapshot_at"].isoformat(), report["summary"])

    def test_backlog_and_capacity_are_hypotheses(self):
        report = report_for()
        self.assertEqual(
            report["hypotheses"],
            [
                {"label": "hypothesis", "statement": "Fulfilment backlog"},
                {"label": "hypothesis", "statement": "Capacity constraint"},
            ],
        )
        outside = {key: value for key, value in report.items() if key != "hypotheses"}
        text = repr(outside).lower()
        self.assertNotIn("backlog", text)
        self.assertNotIn("capacity", text)
        self.assertNotIn("causes", report)

    def test_scope_titles(self):
        standard = report_for()
        overall = report_for(scope="overall")
        self.assertEqual(standard["title"], "Late shipping incident: Standard Class")
        self.assertIn("The Standard Class late shipping rate", standard["summary"])
        self.assertEqual(overall["title"], "Late shipping incident: overall")
        self.assertIn("The overall late shipping rate", overall["summary"])

    def test_schema_keeps_the_copied_rates(self):
        payload = IncidentReport.model_validate(report_for()).model_dump(mode="json")
        self.assertEqual(payload["evidence"]["observed_rate"], "0.7")
        self.assertEqual(payload["evidence"]["baseline_rate"], "0.4")
        self.assertEqual(payload["report_kind"], "template")
        self.assertTrue(all(item["label"] == "hypothesis" for item in payload["hypotheses"]))


if __name__ == "__main__":
    unittest.main()
