"""Published research must replay exactly with no network access."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research import archive, source, study
from research.__main__ import guard_branch, run


class ResearchTests(unittest.TestCase):
    def test_published_artifacts_match_the_snapshot(self):
        with patch.object(archive, "download", side_effect=AssertionError("Offline only")):
            run("check")

    def test_refresh_requires_a_feature_branch(self):
        for name in ("main", "master", "gh-pages", ""):
            with patch("subprocess.check_output", return_value=name):
                with self.assertRaises(ValueError):
                    guard_branch()
        with patch("subprocess.check_output", side_effect=["research/test", " M README.md"]):
            with self.assertRaises(ValueError):
                guard_branch()

    def test_second_vintage_preserves_parent_and_detects_revision(self):
        first = archive.read_history()[0]
        r = json.loads((archive.SNAPSHOTS / first["name"]).read_bytes())
        rows = r["observations"]
        rows[-1]["index_hundredths"] += 1

        def fake_collect(get):
            for item in r["sources"]:
                get(item["url"])
            return rows

        with patch.object(source, "collect", fake_collect):
            entry, raw = archive.acquire([first], fetch=lambda url: b"new feed")
        with TemporaryDirectory() as folder:
            tmp = Path(folder)
            (tmp / first["name"]).write_bytes((archive.SNAPSHOTS / first["name"]).read_bytes())
            (tmp / entry["name"]).write_bytes(raw)
            chain = archive.read_history(tmp)
            self.assertEqual(len(chain), 2)
            self.assertEqual(archive.changes(chain)["revised"], 1)
            self.assertEqual(json.loads(raw)["parent_sha256"], first["sha256"])
            self.assertEqual(archive.changes(chain)["added"], 0)
            self.assertTrue(study.change(first["rows"], chain[-1]["rows"]))

    def test_order_grid_matches_the_source_pipeline(self):
        from research import cohorts
        import os
        if not (cohorts.DATA / "orders_enriched.csv").exists() and not os.getenv("OLIST_REQUIRE_RAW_DATA"):
            self.skipTest("Run python src/run_pipeline.py for the full order-level check")
        self.assertEqual(cohorts.read(), cohorts.build())

    def test_whole_cent_limit_includes_all_orders_and_fixed_cost(self):
        from decimal import Decimal
        self.assertEqual(study.ceiling_cents(1,3,Decimal("10")), 333)
        self.assertEqual(study.ceiling_cents(0,3,40,1), -34)
        self.assertEqual(study.ceiling_cents(0,100,40), 0)
        self.assertEqual(study.ceiling_cents(866,7955,40), 435)
        for bad in ((1,0,40),(-1,1,40),(1,1,-1),(2,1,40),(1,1,40,-2)):
            with self.assertRaises(ValueError):
                study.ceiling_cents(*bad)

    def test_flat_and_indexed_cases_coincide_without_inflation(self):
        rows = [dict(key="201808",index_hundredths=500),dict(key="201809",index_hundredths=500,monthly_bp=0)]
        data = study.analyze(rows)
        self.assertEqual(data["required_pp"]["flat"],12.5)
        self.assertEqual(data["factor"],1)
        self.assertTrue(all(x["flat_cents"] == x["indexed_cents"] for x in data["grid"]))
        self.assertFalse(data["robust"])

    def test_cohorts_reconcile_and_sensitivity_is_monotone(self):
        result = study.analyze(archive.read_history()[-1]["rows"])
        self.assertLessEqual(abs(result["bcb_error_bp"]),1)
        rows = result["grid"]
        self.assertEqual(len(rows),72)
        for r in [x for x in rows if x["period"] == "all"]:
            group = {x["period"]: x for x in rows if all(x[k] == r[k] for k in ("share","rule","days"))}
            for measure in ("orders","gains"):
                self.assertEqual(sum(group[y][measure] for y in ("2016","2017","2018")), r[measure])
            if r["share"] == 60:
                lower = next(x for x in rows if x["share"] == 30 and all(
                    x[k] == r[k] for k in ("period","days","rule")))
                self.assertLessEqual(lower["gains"], r["gains"])
