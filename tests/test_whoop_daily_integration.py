"""whoop_daily orchestration with mocks (no WHOOP API)."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from scripts import whoop_daily as daily


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class WhoopDailyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bundle = json.loads((FIXTURES / "day_bundle_sample.json").read_text())

    def test_dry_run_fetches_and_prints(self) -> None:
        anchor = date(2026, 12, 5)
        with (
            mock.patch.object(daily, "require_oauth_credentials"),
            mock.patch.object(daily, "fetch_day", return_value=self.bundle) as mock_day,
            mock.patch.object(daily, "fetch_rolling_bundles", return_value=[self.bundle]),
            mock.patch.object(daily, "send_message") as mock_tg,
            mock.patch("builtins.print"),
        ):
            daily.run(
                anchor=anchor,
                week_mode=False,
                dry_run=True,
                no_telegram=False,
            )
        mock_day.assert_called_once_with(anchor)
        mock_tg.assert_called_once()
        self.assertIn("2026-12-05", mock_tg.call_args[0][0])

    def test_dry_run_writes_prefixed_brief(self) -> None:
        anchor = date(2026, 12, 5)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                mock.patch.object(daily, "DATA_DIR", root),
                mock.patch.object(daily, "DAILY_DIR", root / "daily"),
                mock.patch.object(daily, "LATEST_JSON", root / "latest.json"),
                mock.patch.object(daily, "ROLLING_MD", root / "rolling-7d.md"),
                mock.patch.object(daily, "CURSOR_AGENT_BRIEF", root / "cursor-agent-brief.md"),
                mock.patch.object(daily, "require_oauth_credentials"),
                mock.patch.object(daily, "fetch_day", return_value=self.bundle),
                mock.patch.object(daily, "fetch_rolling_bundles", return_value=[self.bundle]),
                mock.patch.object(daily, "send_message"),
                mock.patch("builtins.print"),
            ):
                daily.run(
                    anchor=anchor,
                    week_mode=False,
                    dry_run=True,
                    no_telegram=True,
                )
            brief = root / "cursor-agent-brief.md"
            self.assertTrue(brief.is_file())
            self.assertIn("[dry-run]", brief.read_text())
            self.assertFalse((root / "daily" / "2026-12-05.md").is_file())

    def test_writes_files_when_not_dry_run(self) -> None:
        anchor = date(2026, 12, 5)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                mock.patch.object(daily, "DATA_DIR", root),
                mock.patch.object(daily, "DAILY_DIR", root / "daily"),
                mock.patch.object(daily, "LATEST_JSON", root / "latest.json"),
                mock.patch.object(daily, "ROLLING_MD", root / "rolling-7d.md"),
                mock.patch.object(daily, "CURSOR_AGENT_BRIEF", root / "cursor-agent-brief.md"),
                mock.patch.object(daily, "require_oauth_credentials"),
                mock.patch.object(daily, "fetch_day", return_value=self.bundle),
                mock.patch.object(daily, "fetch_rolling_bundles", return_value=[self.bundle]),
                mock.patch.object(daily, "send_message"),
            ):
                daily.run(
                    anchor=anchor,
                    week_mode=False,
                    dry_run=False,
                    no_telegram=True,
                )
            md_path = root / "daily" / "2026-12-05.md"
            self.assertTrue(md_path.is_file())
            self.assertIn("67%", md_path.read_text())
            self.assertTrue((root / "latest.json").is_file())
            self.assertTrue((root / "rolling-7d.md").is_file())
            brief = root / "cursor-agent-brief.md"
            self.assertTrue(brief.is_file())
            self.assertIn("67%", brief.read_text())

    def test_default_anchor_is_yesterday_msk(self) -> None:
        fake_today = date(2026, 12, 7)
        with mock.patch.object(daily, "today_msk", return_value=fake_today):
            self.assertEqual(daily.default_anchor_msk(), date(2026, 12, 6))

    def test_main_without_date_uses_default_anchor(self) -> None:
        fake_anchor = date(2026, 12, 6)
        with (
            mock.patch.object(daily, "default_anchor_msk", return_value=fake_anchor),
            mock.patch.object(daily, "run") as mock_run,
        ):
            daily.main([])
        mock_run.assert_called_once_with(
            anchor=fake_anchor,
            week_mode=False,
            dry_run=False,
            no_telegram=False,
        )

    def test_week_mode_sends_second_message(self) -> None:
        anchor = date(2026, 12, 3)
        week_payload = {
            "start": "2026-12-01",
            "sleep": [],
            "recovery": [],
            "cycles": [],
            "workouts": [],
        }
        with (
            mock.patch.object(daily, "require_oauth_credentials"),
            mock.patch.object(daily, "fetch_day", return_value=self.bundle),
            mock.patch.object(daily, "fetch_rolling_bundles", return_value=[self.bundle]),
            mock.patch.object(daily, "fetch_week", return_value=week_payload) as mock_week,
            mock.patch.object(daily, "send_message") as mock_tg,
        ):
            daily.run(
                anchor=anchor,
                week_mode=True,
                dry_run=True,
                no_telegram=False,
            )
        monday = anchor - timedelta(days=anchor.weekday())
        mock_week.assert_called_once_with(monday)
        self.assertEqual(mock_tg.call_count, 2)


if __name__ == "__main__":
    unittest.main()