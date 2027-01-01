"""Regression and trial-design checks independent of the dashboard implementation."""
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.pilot import evaluate
from src.route_analysis import _counts, _transit_case

ROOT = Path(__file__).resolve().parents[1]


class RouteEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads((ROOT / "data/processed/dashboard_data.json").read_text())
        cls.redesign = cls.payload["redesign"]
        cls.route = cls.redesign["route"]
        df = pd.read_csv(ROOT / "data/processed/orders_enriched.csv",
                         parse_dates=["order_delivered_customer_date", "order_estimated_delivery_date"])
        cls.clean = df.loc[df.is_clean_cycle]

    def test_deadlines_and_handoff_denominators(self):
        df = self.clean
        delivered, promised = df.order_delivered_customer_date, df.order_estimated_delivery_date
        strict, date = delivered > promised, delivered.dt.date > promised.dt.date
        self.assertEqual((len(df), int(strict.sum()), int(date.sum())), (95082, 7792, 6509))
        self.assertEqual(self.route["changed"], int((strict ^ date).sum()))
        self.assertEqual(self.route["midnight"], len(df))
        self.assertTrue(df.is_calendar_late.eq(date).all())
        for rule, late in (("timestamp", strict), ("calendar", date)):
            for name, group in [("lane", df.corridor.eq("SP -> RJ")),
                                ("single", df.corridor.eq("SP -> RJ") & df.seller_nunique.eq(1))]:
                row = self.route[rule][name]
                self.assertEqual(row["late"], int((group & late).sum()))
                self.assertEqual(row["handoff_met"], int((group & late & df.is_seller_late.eq(0)).sum()))
                self.assertEqual(row["handoff_met"] + row["handoff_late"], row["late"])
        self.assertEqual(self.route["calendar"]["single"]["handoff_met"], 906)
        self.assertIsNone(self.route["calendar"]["year"]["2016"]["met_share"])

    def test_same_day_and_next_midnight(self):
        orders = pd.DataFrame({
            "order_estimated_delivery_date": pd.to_datetime(["2018-05-01"]*3),
            "order_delivered_customer_date": pd.to_datetime([
                "2018-05-01 00:00:00", "2018-05-01 23:59:59", "2018-05-02 00:00:00"]),
            "h3_carrier_days": [1., 2., 3.],
        })
        case = _transit_case(orders, 5.5, .60)
        self.assertEqual(case["calendar"]["before_late"], 1)
        self.assertEqual(case["timestamp"]["before_late"], 2)
        self.assertIsNone(case["calendar"]["brl_per_recovered"])

    def test_exact_national_model_and_coverage_sensitivity(self):
        df = self.clean
        on_card = df.primary_payment_type.eq("credit_card")
        b = (df.h1_payment_days - df.loc[on_card, "h1_payment_days"].median()).clip(lower=0)
        b = b.where(df.primary_payment_type.eq("boleto"), 0)
        seller = df.seller_delay_vs_limit_days.clip(lower=0, upper=df.h2_seller_days)
        after = df.delivery_delay_vs_est_days - .8 * b - .75 * seller
        transit = pd.Series(0., index=df.index)
        se = df.seller_region.eq("Southeast")
        for hub, eligible in {
            "northeast_hub": se & df.customer_region.eq("Northeast"),
            "north_hub": se & df.customer_region.eq("North"),
            "rj_crossdock": df.corridor.eq("SP -> RJ"),
            "south_hub": se & df.customer_region.eq("South"),
        }.items():
            days = self.redesign["hub_benchmarks"][hub]["target_carrier_days"]
            transit.loc[eligible] = (df.loc[eligible, "h3_carrier_days"] - days).clip(lower=0)
        assignment = self.route["assignment"]
        self.assertEqual(assignment["partial_late"], int((after > .6 * transit).sum()))
        self.assertAlmostEqual(assignment["random_rate"],
                               .4 * after.gt(0).mean() + .6 * (after > transit).mean())
        self.assertLess(assignment["partial_rate"], assignment["random_rate"])
        self.assertEqual(self.redesign["scenarios"]["combined_target"]["late_orders_eliminated"], 3686)
        for fraction in (0, 1):
            a, b = _counts(after, transit, fraction)
            self.assertEqual(a, b)
        with self.assertRaises(ValueError):
            _counts(after, transit, 1.1)

    def test_cost_scope_and_consistent_artifacts(self):
        pilot = self.route["pilot"]
        self.assertEqual(pilot["eligible"], 7955)
        for c in pilot["cases"]:
            for rule in ["timestamp", "calendar"]:
                self.assertAlmostEqual(c[rule]["brl_per_recovered"] * c[rule]["incremental_on_time"],
                                       pilot["eligible"] * pilot["extra_per_order_brl"])
        levels = self.route["combined_sensitivity"]
        self.assertEqual([s["target_days"] for s in levels], [2.23, 4.5, 5.5, 6.5])
        cycles = [s["mean_cycle_days"] for s in levels]
        self.assertTrue(np.all(np.diff(cycles) > 0))
        for name in ["dashboard_data.json", "dashboard_data.js"]:
            text = (ROOT / "dashboard/data" / name).read_text()
            self.assertEqual(json.loads(text.removeprefix("window.OLIST_DASHBOARD_DATA = ").rstrip(";\n")), self.payload)
        intro = (ROOT / "README.md").read_text().split("<!-- results:start -->")[1].split(
            "<!-- results:end -->")[0].strip()
        self.assertIn(intro, (ROOT / "reports/olist_operations_report.md").read_text())


class FutureTrial(unittest.TestCase):
    def setUp(self):
        self.pairs = pd.DataFrame([
            {"pair_id": i, "order_id": f"{i}-{arm}", "seller_id": i, "arm": arm,
             "ship_week": 12, "promised_days": 8, "size_band": "M", "promised_date": "2026-03-20",
             "final_promise": "2026-03-20", "carrier_scan": "2026-03-15",
             "delivered_at": "2026-03-20 22:00" if arm == "pickup" else "2026-03-21 00:00",
             "freight_brl": 12 if arm == "pickup" else 10, "cancelled": 0}
            for i in range(3) for arm in ("pickup", "usual")
        ])

    def test_matched_cost_and_no_benefit(self):
        measured = evaluate(self.pairs)
        self.assertEqual(measured["brl_per_extra_on_time"], 2)
        self.assertEqual(measured["seller_bootstrap_95"], [1., 1.])
        self.assertEqual(measured["decision"], "Review for expansion")
        self.assertEqual(evaluate(self.pairs, ceiling=1)["decision"], "Hold")
        self.pairs["delivered_at"] = "2026-03-20"
        self.assertIsNone(evaluate(self.pairs)["brl_per_extra_on_time"])

    def test_missing_outcomes_and_extended_promises_block_expansion(self):
        for column, value in (("delivered_at", None), ("carrier_scan", None),
                              ("final_promise", "2026-03-22"), ("cancelled", 1)):
            altered = self.pairs.copy()
            altered.loc[0, column] = value
            self.assertEqual(evaluate(altered)["decision"], "Hold")

    def test_invalid_pairs_fail(self):
        with self.assertRaises(ValueError):
            evaluate(self.pairs.iloc[1:])
        self.pairs.loc[0, "size_band"] = "XL"
        with self.assertRaises(ValueError):
            evaluate(self.pairs)
