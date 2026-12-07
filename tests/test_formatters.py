"""Formatter tests using fixtures (no network)."""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

from scripts import formatters as fmt
from scripts.whoop_client import msk_calendar_window


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class MskWindowTests(unittest.TestCase):
    def test_msk_midnight_to_utc(self) -> None:
        start, end = msk_calendar_window(date(2026, 12, 5), date(2026, 12, 6))
        self.assertEqual(start, "2026-12-04T21:00:00.000Z")
        self.assertEqual(end, "2026-12-05T21:00:00.000Z")


class FormatterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bundle = json.loads((FIXTURES / "day_bundle_sample.json").read_text())

    def test_daily_markdown_contains_metrics(self) -> None:
        text = fmt.daily_markdown(self.bundle)
        self.assertIn("2026-12-05", text)
        self.assertIn("67%", text)
        self.assertIn("84%", text)
        self.assertIn("12.4", text)
        self.assertIn("running", text)

    def test_daily_html_escapes_and_structure(self) -> None:
        text = fmt.daily_html(self.bundle)
        self.assertIn("<b>WHOOP 2026-12-05</b>", text)
        self.assertIn("Recovery 67%", text)
        self.assertNotIn("<script", text)

    def test_rolling_7d_markdown_table(self) -> None:
        text = fmt.rolling_7d_markdown([self.bundle])
        self.assertIn("rolling 7 days", text)
        self.assertIn("2026-12-05", text)
        self.assertIn("67%", text)

    def test_week_html_from_synthetic_week(self) -> None:
        week = {
            "start": "2026-12-01",
            "end": "2026-12-07",
            "timezone": "Europe/Moscow",
            "sleep": self.bundle["sleep"],
            "recovery": self.bundle["recovery"],
            "cycles": self.bundle["cycles"],
            "workouts": self.bundle["workouts"],
        }
        text = fmt.week_html(week)
        self.assertIn("WHOOP week", text)
        self.assertIn("2026-12-01", text)
        self.assertIn("Mon 12-01", text)
        self.assertIn("67%", text)


if __name__ == "__main__":
    unittest.main()