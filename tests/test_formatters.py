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
        self.assertIn("HRV", text)
        self.assertIn("58 bpm", text)
        self.assertIn("8h 10m", text)
        self.assertIn("375 kcal", text)
        self.assertIn("142", text)

    def test_daily_html_escapes_and_structure(self) -> None:
        text = fmt.daily_html(self.bundle)
        self.assertIn("<b>WHOOP 2026-12-05</b>", text)
        self.assertIn("<b>Recovery</b>", text)
        self.assertIn("67%", text)
        self.assertIn("HRV", text)
        self.assertIn("<b>Sleep</b>", text)
        self.assertIn("deep", text)
        self.assertIn("1h 5m", text)
        self.assertNotIn("<script", text)

    def test_workout_and_kj_conversion_helpers(self) -> None:
        self.assertEqual(fmt._kj_to_kcal(4184.0), 1000)
        self.assertEqual(fmt._ms_to_duration_hm(3900000), "1h 5m")

    def test_cursor_agent_brief_compact(self) -> None:
        text = fmt.cursor_agent_brief(
            self.bundle, Path("/Users/me/whoop-data/daily/2026-12-05.md")
        )
        self.assertIn("2026-12-05", text)
        self.assertIn("67%", text)
        self.assertIn("84%", text)
        self.assertIn("strain 12.4", text)
        self.assertIn("running", text)
        self.assertIn("2026-12-05.md", text)
        self.assertLess(len(text.encode("utf-8")), 2048)
        dry = fmt.cursor_agent_brief(
            self.bundle, "~/whoop-data/daily/2026-12-05.md", dry_run=True
        )
        self.assertIn("[dry-run]", dry)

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