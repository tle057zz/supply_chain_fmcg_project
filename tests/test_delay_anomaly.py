"""Threshold checks for the late-rate alert. No warehouse and no ground truth."""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines" / "gold"))

import detect_delay_anomaly as detector


def rate(late: int, outcomes: int) -> Decimal:
    return detector._rate(late, outcomes)


class DelayAnomalyPersistenceTest(unittest.TestCase):
    def test_alert_is_unique_by_metric_scope_and_batch(self):
        sql = (ROOT / "pipelines" / "gold" / "005_gold_business_alerts.sql").read_text(
            encoding="utf-8"
        )
        detector_source = (
            ROOT / "pipelines" / "gold" / "detect_delay_anomaly.py"
        ).read_text(encoding="utf-8")
        alerts = (ROOT / "backend" / "app" / "alerts.py").read_text(encoding="utf-8")
        self.assertIn("UNIQUE (metric, scope, batch_id)", sql)
        self.assertIn("ON CONFLICT (metric, scope, batch_id) DO NOTHING", detector_source)
        self.assertNotIn("WHERE snapshot_at = %s", alerts)


class DelayAnomalyRuleTest(unittest.TestCase):
    def test_small_sample_does_not_alert(self):
        observed = rate(20, 20)
        baseline = rate(0, 100)
        self.assertFalse(detector.rate_exceeds(observed, baseline, 20, 100))
        self.assertFalse(detector.rate_exceeds(observed, baseline, 200, 99))

    def test_exact_threshold_does_not_alert(self):
        baseline = Decimal("0.40000000")
        observed = baseline + detector.DELTA_THRESHOLD
        self.assertFalse(detector.rate_exceeds(observed, baseline, 1000, 1000))

    def test_clean_standard_class_jump_stays_under_the_rule(self):
        # Outcome batches 0001–0002 versus 0003 in the clean replay.
        baseline_late = 189 + 217
        baseline_n = 633 + 633
        observed_late = 251
        observed_n = 569
        self.assertFalse(
            detector.rate_exceeds(
                rate(observed_late, observed_n),
                rate(baseline_late, baseline_n),
                observed_n,
                baseline_n,
            )
        )

    def test_delay_spike_clears_the_rule(self):
        # Clean outcome batches 0001–0005 versus spiked batch 0006.
        # Counts come from the batch files. The detector does not read them.
        baseline_late = 479 + 514 + 553 + 527 + 560
        baseline_n = 5000
        observed_late = 682
        observed_n = 1000
        self.assertTrue(
            detector.rate_exceeds(
                rate(observed_late, observed_n),
                rate(baseline_late, baseline_n),
                observed_n,
                baseline_n,
            )
        )
        standard_baseline_late = 189 + 217 + 251 + 195 + 240
        standard_baseline_n = 633 + 633 + 569 + 597 + 606
        standard_observed_late = 344
        standard_observed_n = 605
        self.assertTrue(
            detector.rate_exceeds(
                rate(standard_observed_late, standard_observed_n),
                rate(standard_baseline_late, standard_baseline_n),
                standard_observed_n,
                standard_baseline_n,
            )
        )


if __name__ == "__main__":
    unittest.main()
