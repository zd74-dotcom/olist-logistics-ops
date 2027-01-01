"""Automated unit and integration tests for the Olist logistics analytics pipeline."""

from __future__ import annotations

import json
import math
import os
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.download_data import REQUIRED_FILES
from src.redesign_model import HUB_IDS, replay_from_micro_cohorts


class TestOlistPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_dir = ROOT_DIR / "data" / "raw"
        cls.proc_dir = ROOT_DIR / "data" / "processed"
        cls.dash_dir = ROOT_DIR / "dashboard"
        cls.fig_dir = ROOT_DIR / "reports" / "figures"
        cls.report_path = ROOT_DIR / "reports" / "olist_operations_report.md"

        orders_raw_path = cls.raw_dir / "olist_orders_dataset.csv"
        orders_enriched_path = cls.proc_dir / "orders_enriched.csv"
        cls.orders_raw = pd.read_csv(orders_raw_path) if orders_raw_path.exists() else None
        cls.orders_enriched = pd.read_csv(orders_enriched_path) if orders_enriched_path.exists() else None
        cls.dashboard_data = json.loads((cls.dash_dir / "data" / "dashboard_data.json").read_text(encoding="utf-8"))

    def _require_raw_data(self) -> None:
        if self.orders_raw is None or self.orders_enriched is None:
            if os.environ.get("OLIST_REQUIRE_RAW_DATA") == "1":
                self.fail("Raw/processed datasets missing while OLIST_REQUIRE_RAW_DATA=1")
            self.skipTest(
                "Raw/processed datasets not present locally; run 'python3 src/run_pipeline.py' for full data-grain tests."
            )

    def test_01_raw_files_present_and_scale(self) -> None:
        self._require_raw_data()
        for fname in REQUIRED_FILES:
            fpath = self.raw_dir / fname
            self.assertTrue(fpath.exists(), f"Missing raw CSV: {fname}")
            self.assertGreater(fpath.stat().st_size, 0, f"Empty raw CSV: {fname}")
        self.assertGreaterEqual(len(self.orders_raw), 95000)

    def test_02_strict_order_grain_no_fanout(self) -> None:
        self._require_raw_data()
        self.assertEqual(len(self.orders_enriched), len(self.orders_raw))
        self.assertEqual(self.orders_enriched["order_id"].nunique(), len(self.orders_raw))

    def test_03_additive_handoff_identity_and_non_negativity(self) -> None:
        self._require_raw_data()
        clean = self.orders_enriched[self.orders_enriched["is_clean_cycle"] == True]  # noqa: E712
        self.assertGreater(len(clean), 90000)
        self.assertTrue((clean["h1_payment_days"] >= 0).all())
        self.assertTrue((clean["h2_seller_days"] >= 0).all())
        self.assertTrue((clean["h3_carrier_days"] >= 0).all())
        diff = np.abs(
            (clean["h1_payment_days"] + clean["h2_seller_days"] + clean["h3_carrier_days"])
            - clean["total_cycle_days"]
        )
        self.assertLess(float(diff.max()), 1e-6)

    def test_04_rates_in_unit_interval_and_pareto_monotonic(self) -> None:
        kpi = self.dashboard_data["summary_kpis"]
        for key in [
            "late_delivery_rate",
            "seller_late_rate",
            "cancellation_rate",
            "one_star_rate_overall",
            "one_star_rate_ontime",
            "one_star_rate_late",
        ]:
            val = kpi[key]
            self.assertGreaterEqual(val, 0.0, f"{key} < 0")
            self.assertLessEqual(val, 1.0, f"{key} > 1")

        # Late delivery should strongly elevate 1-star review rate
        self.assertGreater(kpi["one_star_rate_late"], kpi["one_star_rate_ontime"])

        # Pareto cumulative shares across all 27 states must be monotonic and end at 1.0
        states = self.dashboard_data["pareto"]["states"]["items"]
        self.assertEqual(len(states), 27)
        cums = [s["cum_late_share"] for s in states]
        for i in range(1, len(cums)):
            self.assertGreaterEqual(cums[i], cums[i - 1])
        self.assertAlmostEqual(cums[-1], 1.0, places=4)

        # Categories Pareto monotonic
        cats = self.dashboard_data["pareto"]["categories"]["items"]
        cat_cums = [c["cum_late_share"] for c in cats]
        for i in range(1, len(cat_cums)):
            self.assertGreaterEqual(cat_cums[i], cat_cums[i - 1])
        self.assertLessEqual(cat_cums[-1], 1.0001)

    def test_05_redesign_monotonicity_and_zero_lever(self) -> None:
        rd = self.dashboard_data["redesign"]
        base = rd["scenarios"]["baseline"]
        comb = rd["scenarios"]["combined_target"]

        # Baseline has zero savings
        self.assertAlmostEqual(base["mean_days_saved"], 0.0, places=5)
        self.assertEqual(base["late_orders_eliminated"], 0)

        # Combined strictly improves cycle time, late rate, and expected 1-star rate
        self.assertLess(comb["mean_cycle_days"], base["mean_cycle_days"])
        self.assertLess(comb["late_delivery_rate"], base["late_delivery_rate"])
        self.assertLess(comb["expected_one_star_rate"], base["expected_one_star_rate"])
        self.assertGreater(comb["late_orders_eliminated"], 0)
        self.assertGreater(comb["wip_freed_orders"], 0)

        # Each individual lever improves cycle time vs baseline
        for lever_key in ["payment_only", "seller_sla_only", "regional_hubs_only"]:
            self.assertLess(rd["scenarios"][lever_key]["mean_cycle_days"], base["mean_cycle_days"])

    def test_06_micro_cohort_simulator_fidelity(self) -> None:
        rd = self.dashboard_data["redesign"]
        cohorts = rd["micro_cohorts"]
        curve = rd["one_star_curve"]
        lam = rd["daily_throughput_lambda"]

        # Zero-lever parity
        zero_sim = replay_from_micro_cohorts(cohorts, curve, lam, 0.0, 0.0, [], 0.0)
        base = rd["scenarios"]["baseline"]
        self.assertAlmostEqual(zero_sim["mean_cycle_days"], base["mean_cycle_days"], delta=0.05)
        self.assertAlmostEqual(zero_sim["late_delivery_rate"], base["late_delivery_rate"], delta=0.005)

        # Combined lever parity
        comb_sim = replay_from_micro_cohorts(cohorts, curve, lam, 0.80, 0.75, list(HUB_IDS), 0.60)
        comb = rd["scenarios"]["combined_target"]
        cycle_diff = abs(comb_sim["mean_cycle_days"] - comb["mean_cycle_days"])
        late_diff_pp = abs(comb_sim["late_delivery_rate"] - comb["late_delivery_rate"]) * 100.0
        self.assertLess(cycle_diff, 0.25, f"Cycle diff {cycle_diff:.4f}d >= 0.25d")
        self.assertLess(late_diff_pp, 1.0, f"Late rate diff {late_diff_pp:.3f} pp >= 1.0 pp")

    def test_07_no_nan_in_json_and_all_artifacts_exist(self) -> None:
        def _assert_no_nan(obj: object) -> None:
            if isinstance(obj, dict):
                for v in obj.values():
                    _assert_no_nan(v)
            elif isinstance(obj, list):
                for v in obj:
                    _assert_no_nan(v)
            elif isinstance(obj, float):
                self.assertFalse(math.isnan(obj) or math.isinf(obj))

        _assert_no_nan(self.dashboard_data)

        self.assertTrue((self.dash_dir / "data" / "dashboard_data.js").exists())
        self.assertTrue((self.dash_dir / "vendor" / "plotly.min.js").exists())
        self.assertGreater((self.dash_dir / "vendor" / "plotly.min.js").stat().st_size, 1_000_000)

        expected_figs = [
            "01_cycle_time_decomposition.png",
            "02_payment_and_seller_bottlenecks.png",
            "03_pareto_states_categories.png",
            "04_regional_corridors_heatmap.png",
            "05_kpi_control_tower_trends.png",
            "06_redesign_before_after.png",
        ]
        for fname in expected_figs:
            p = self.fig_dir / fname
            self.assertTrue(p.exists(), f"Missing figure: {fname}")
            self.assertGreater(p.stat().st_size, 15_000, f"Suspiciously small figure: {fname}")

        self.assertTrue(self.report_path.exists())
        self.assertGreater(self.report_path.stat().st_size, 4_000)


if __name__ == "__main__":
    unittest.main()
