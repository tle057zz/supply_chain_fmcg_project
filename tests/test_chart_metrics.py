"""Pandas chart grains roll up to the same snapshot totals."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

import pandas as pd

from backend.app.charts import assemble_charts
from pipelines.gold.publish_chart_metrics import build_chart_frames


def sample_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    orders = pd.DataFrame(
        [
            {
                "order_id": 1,
                "order_date_key": date(2015, 1, 10),
                "shipping_mode": "Standard Class",
                "market": "LATAM",
                "order_region": "Central America",
                "units": 2,
                "revenue": Decimal("20.00"),
                "profit": Decimal("4.00"),
            },
            {
                "order_id": 2,
                "order_date_key": date(2015, 2, 3),
                "shipping_mode": "First Class",
                "market": "Europe",
                "order_region": "Western Europe",
                "units": 1,
                "revenue": Decimal("15.00"),
                "profit": Decimal("3.00"),
            },
        ]
    )
    items = pd.DataFrame(
        [
            {
                "order_id": 1,
                "shipping_mode": "Standard Class",
                "order_item_quantity": 2,
                "order_item_total": Decimal("20.00"),
                "order_profit": Decimal("4.00"),
            },
            {
                "order_id": 2,
                "shipping_mode": "First Class",
                "order_item_quantity": 1,
                "order_item_total": Decimal("15.00"),
                "order_profit": Decimal("3.00"),
            },
        ]
    )
    outcomes = pd.DataFrame(
        [
            {
                "order_id": 1,
                "shipping_date_key": date(2015, 1, 14),
                "shipping_mode": "Standard Class",
                "days_for_shipment_scheduled": 4,
                "days_for_shipping_real": 4,
                "late_delivery_risk": False,
            },
            {
                "order_id": 2,
                "shipping_date_key": date(2015, 2, 5),
                "shipping_mode": "First Class",
                "days_for_shipment_scheduled": 1,
                "days_for_shipping_real": 2,
                "late_delivery_risk": True,
            },
        ]
    )
    return orders, items, outcomes


class ChartMetricsTest(unittest.TestCase):
    def test_pandas_grains_match_source_totals(self):
        frames = build_chart_frames(*sample_frames())
        mode = frames["mode"]
        self.assertEqual(int(mode["orders"].sum()), 2)
        self.assertEqual(Decimal(str(mode["revenue"].sum())), Decimal("35.00"))
        self.assertEqual(int(mode["outcome_count"].sum()), 2)
        self.assertEqual(int(mode["late_count"].sum()), 1)
        first = mode[mode["shipping_mode"] == "First Class"].iloc[0]
        self.assertEqual(int(first["late_count"]), 1)
        self.assertEqual(float(first["scheduled_days_sum"]), 1.0)
        self.assertEqual(float(first["real_days_sum"]), 2.0)
        self.assertEqual(int(frames["monthly_orders"]["orders"].sum()), 2)
        self.assertEqual(int(frames["monthly_late"]["late_count"].sum()), 1)
        self.assertEqual(int(frames["region"]["orders"].sum()), 2)

    def test_api_rollup_filters_market_and_keeps_click_figures(self):
        frames = build_chart_frames(*sample_frames())
        snapshot = {
            "snapshot_at": "2015-02-06T00:00:00Z",
            "late_shipping_rate": Decimal("0.50000000"),
        }
        payload = assemble_charts(
            snapshot,
            frames["mode"],
            frames["monthly_orders"],
            frames["monthly_late"],
            frames["region"],
            market="Europe",
            shipping_mode=None,
        )
        self.assertEqual(len(payload["late_by_mode"]), 1)
        row = payload["late_by_mode"][0]
        self.assertEqual(row["shipping_mode"], "First Class")
        self.assertEqual(row["orders"], 1)
        self.assertEqual(row["late_count"], 1)
        self.assertEqual(row["avg_scheduled_days"], Decimal("1.00"))
        self.assertEqual(row["avg_real_days"], Decimal("2.00"))
        self.assertEqual(payload["by_region"][0]["order_region"], "Western Europe")
        self.assertEqual(len(payload["monthly"]), 1)
        self.assertEqual(payload["monthly"][0]["month_start"], date(2015, 2, 1))


if __name__ == "__main__":
    unittest.main()
