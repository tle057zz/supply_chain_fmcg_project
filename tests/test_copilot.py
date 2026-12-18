"""Copilot answers cite read-only tool numbers and withhold a mismatch."""

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from backend.app.copilot import Claim, Draft, answer_question, finish_draft, number_tokens
from backend.app.schemas import CopilotAnswer, CopilotQuery

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = datetime(2026, 3, 2, tzinfo=timezone.utc)


def kpi_payload() -> dict:
    return {
        "snapshot_at": SNAPSHOT,
        "run_id": 6,
        "market": None,
        "shipping_mode": None,
        "totals": {
            "orders": 1347,
            "units": 8984,
            "revenue": Decimal("713830.48"),
            "profit": Decimal("83036.28"),
            "outcome_count": 3000,
            "late_count": 1546,
            "late_shipping_rate": Decimal("0.51533333"),
        },
        "slices": [
            {
                "market": "LATAM",
                "shipping_mode": "Standard Class",
                "orders": 800,
                "units": 4000,
                "revenue": Decimal("400000.00"),
                "profit": Decimal("40000.00"),
                "outcome_count": 1000,
                "late_count": 400,
                "late_shipping_rate": Decimal("0.40000000"),
            }
        ],
    }


def alert_payload() -> dict:
    return {
        "snapshot_at": SNAPSHOT,
        "total": 1,
        "alerts": [
            {
                "alert_id": 6,
                "metric": "late_shipping_rate",
                "scope": "shipping_mode:Standard Class",
                "baseline_rate": Decimal("0.40000000"),
                "observed_rate": Decimal("0.70000000"),
                "baseline_outcome_count": 1000,
                "observed_outcome_count": 200,
                "baseline_late_count": 100,
                "observed_late_count": 50,
                "severity": "high",
                "batch_id": "zzz_ui_approve",
                "threshold_rule": "observed_minus_baseline_gt_0_15",
            }
        ],
    }


class CopilotTest(unittest.TestCase):
    def test_kpi_numbers_match_the_tool_and_a_mismatch_is_withheld(self):
        def loader(market, shipping_mode):
            self.assertIsNone(market)
            self.assertIsNone(shipping_mode)
            return kpi_payload()

        result = answer_question(
            "What are the published orders, revenue, profit, and late shipping rate?",
            loaders={"get_business_kpis": loader},
        )
        CopilotAnswer.model_validate(result)
        self.assertEqual(result["answer_status"], "answered")
        self.assertEqual(result["tool"], "get_business_kpis")
        self.assertEqual(result["model_version"], "template")
        self.assertEqual(result["validation"]["status"], "matched")
        self.assertEqual(result["validation"]["mismatches"], [])
        self.assertIn("1347", result["answer"])
        self.assertIn("713830.48", result["answer"])
        self.assertIn("83036.28", result["answer"])
        self.assertIn("0.51533333", result["answer"])
        self.assertNotIn("0.515333333", result["answer"])
        rate = next(item for item in result["evidence"] if item["metric"] == "late_shipping_rate")
        self.assertEqual(rate["value"], Decimal("0.51533333"))
        self.assertEqual(rate["source"], "gold.current_snapshot")
        self.assertEqual(rate["grain"], "shipping_outcome")
        self.assertEqual(rate["scope"], "overall")

        claims = []
        for item in result["evidence"]:
            text = next(
                token
                for token in number_tokens(result["answer"])
                if Decimal(token) == item["value"]
            )
            claims.append(
                Claim(
                    tool=item["tool"],
                    metric=item["metric"],
                    scope=item["scope"],
                    grain=item["grain"],
                    source=item["source"],
                    path=item["path"],
                    value=item["value"],
                    text=text,
                )
            )
        draft = Draft(
            tool="get_business_kpis",
            parts=[result["answer"].replace("0.51533333", "0.99")],
            claims=claims,
        )
        withheld = finish_draft(
            draft,
            kpi_payload(),
            market=None,
            shipping_mode=None,
            limit=None,
            hypotheses=[],
            started=0,
        )
        self.assertEqual(withheld["answer_status"], "evidence_only")
        self.assertNotIn("0.99", withheld["answer"])
        self.assertIn("0.51533333", withheld["answer"])
        self.assertEqual(withheld["validation"]["status"], "matched")
        self.assertTrue(withheld["validation"]["mismatches"])
        CopilotAnswer.model_validate(withheld)

    def test_alert_rates_are_copied_and_causes_stay_hypotheses(self):
        result = answer_question(
            "Why did late shipping increase?",
            loaders={"investigate_anomaly": lambda market, shipping_mode: alert_payload()},
        )
        self.assertEqual(result["tool"], "investigate_anomaly")
        self.assertIn("do not establish a cause", result["answer"])
        self.assertIn("Hypothesis: Fulfilment backlog.", result["answer"])
        self.assertIn("0.7", result["answer"])
        self.assertIn("0.4", result["answer"])
        self.assertNotIn("0.25", result["answer"])
        self.assertNotIn("0.1", result["answer"])
        self.assertNotIn("zzz_ui_approve", result["answer"])
        self.assertEqual(
            [item["statement"] for item in result["hypotheses"]],
            ["Fulfilment backlog", "Capacity constraint"],
        )
        self.assertTrue(all(item["label"] == "hypothesis" for item in result["hypotheses"]))

    def test_unsupported_questions_do_not_call_a_tool_or_state_a_number(self):
        def explode(market, shipping_mode):
            raise AssertionError("unsupported question called a tool")

        loaders = {"get_business_kpis": explode}
        for question in (
            "select * from gold.fact_orders",
            "What if we lower the late rate?",
            "How did revenue change since last month?",
        ):
            result = answer_question(question, loaders=loaders)
            self.assertEqual(result["answer_status"], "unsupported", question)
            self.assertEqual(number_tokens(result["answer"]), [], question)
            self.assertEqual(result["evidence"], [])
            self.assertIsNone(result["tool"])

    def test_risk_tool_is_bounded_and_copies_the_score_model_name(self):
        payload = {
            "snapshot_at": SNAPSHOT,
            "model_version": "shipping_mode_late_rate_v1",
            "threshold_rate": Decimal("0.51533333"),
            "total": 322,
            "above_threshold_total": 124,
            "predictions": [
                {
                    "order_id": 1430,
                    "risk_score": Decimal("0.62000000"),
                    "baseline_scope": "shipping_mode:Standard Class",
                }
            ],
        }
        result = answer_question(
            "Which open orders are high risk?",
            loaders={"get_high_risk_orders": lambda market, shipping_mode: payload},
        )
        self.assertEqual(result["tool"], "get_high_risk_orders")
        self.assertEqual(result["arguments"]["limit"], 5)
        self.assertEqual(result["score_model_version"], "shipping_mode_late_rate_v1")
        self.assertIn("0.62", result["answer"])
        self.assertIn("1430", result["answer"])
        self.assertNotIn("v1", result["answer"])
        self.assertEqual(result["validation"]["status"], "matched")

    def test_explicit_tool_overrides_the_question_words(self):
        result = answer_question(
            "What is revenue?",
            tool="get_recommendations",
            loaders={
                "get_recommendations": lambda market, shipping_mode: {
                    "snapshot_at": SNAPSHOT,
                    "total": 0,
                    "recommendations": [],
                }
            },
        )
        self.assertEqual(result["tool"], "get_recommendations")
        self.assertIn("No recommendations are stored", result["answer"])
        self.assertEqual(number_tokens(result["answer"]), [])

    def test_mode_breakdown_uses_the_slice_rate(self):
        result = answer_question(
            "Break late shipping down by mode",
            loaders={"analyze_shipping_mode": lambda market, shipping_mode: kpi_payload()},
        )
        self.assertEqual(result["tool"], "analyze_shipping_mode")
        self.assertIn("0.4", result["answer"])
        self.assertNotIn("1347", result["answer"])
        self.assertEqual(result["evidence"][0]["source"], "gold.kpi_by_market_mode")

    def test_blank_question_is_rejected(self):
        with self.assertRaises(ValidationError):
            CopilotQuery.model_validate({"question": "   "})

    def test_module_does_not_embed_sql_or_fact_writes(self):
        source = (ROOT / "backend" / "app" / "copilot.py").read_text(encoding="utf-8")
        for word in ("SELECT", "INSERT", "UPDATE", "DELETE", "gold.fact_"):
            self.assertNotIn(word, source)
