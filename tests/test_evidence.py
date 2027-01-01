"""Regression tests for evidence integrity. No live network access."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research import archive, source


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = archive.read_history()
        cls.entry = cls.history[-1]
        cls.rows = cls.entry["rows"]
        cls.latest = archive.SNAPSHOTS / cls.entry["name"]
        cls.urls = [s["url"] for s in json.loads(cls.latest.read_bytes())["sources"]]

    def validate(self, rows):
        source.validate(rows, self.entry["date"], self.urls)

    def test_incomplete_windows_and_duplicate_keys_fail(self):
        self.validate(self.rows)
        with self.assertRaises(ValueError):
            self.validate(self.rows[:1] + self.rows[2:])
        with self.assertRaises(ValueError):
            source.check_progress(self.rows, self.rows[:-1])
        with self.assertRaises(ValueError):
            self.validate([self.rows[0], *self.rows[:-1]])

    def test_raw_content_cannot_be_silently_rewritten(self):
        with TemporaryDirectory() as tmp:
            first = archive.SNAPSHOTS / self.history[0]["name"]
            (Path(tmp) / first.name).write_bytes(first.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "changed snapshot"):
                archive.read_history(Path(tmp))

    def test_duplicate_refresh_makes_no_new_snapshot(self):
        def collect(get):
            for url in self.urls:
                get(url)
            return self.rows
        with patch.object(source, "collect", collect):
            self.assertIsNone(archive.acquire(self.history, lambda url: b"fixture"))

    def test_revisions_and_retirements_count_once(self):
        common = dict(self.entry, rows=[{"key": "a"}, {"key": "b"}])
        next_entry = dict(common, rows=[{"key": "a", "value": 3}, {"key": "c"}])
        c = archive.changes([common, next_entry])
        self.assertEqual((c["added"], c["left_window"], c["revised"], c["overlap"]), (1, 1, 1, 1))

    def test_future_data_and_unapproved_sources_fail_closed(self):
        with self.assertRaises(ValueError):
            source.validate(self.rows, date(2000, 1, 1), self.urls)
        with self.assertRaises(ValueError):
            archive.download("https://example.org/other-data")

    def test_api_scope_and_price_reconciliation(self):
        series = dict(localidade=dict(id="1", nivel=dict(id="N1"), nome="Brasil"),
                      serie={"201808": "100", "201809": "99.90"})
        level = [dict(id="2266", resultados=[dict(classificacoes=[], series=[series])])]
        rates = [dict(data="01/09/2018", valor="-0.10")]

        def get(url):
            return json.dumps(level if url == source.LEVEL else rates)
        rows = source.collect(get)
        self.validate(rows)
        self.assertEqual(rows[-1]["monthly_bp"], -10)
        self.assertAlmostEqual(float(source.compound(rows)), .999)
        bad = deepcopy(rows)
        bad[-1]["monthly_bp"] = 15
        with self.assertRaises(ValueError):
            self.validate(bad)
        rates.clear()
        with self.assertRaises(ValueError):
            source.collect(get)
        series["localidade"]["id"] = "2"
        with self.assertRaises(ValueError):
            source.collect(get)
