"""fetch_week validation (no network)."""

from __future__ import annotations

import unittest
from datetime import date

from scripts.whoop_client import fetch_week


class FetchWeekTests(unittest.TestCase):
    def test_requires_monday(self) -> None:
        with self.assertRaises(ValueError):
            fetch_week(date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()