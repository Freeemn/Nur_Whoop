"""telegram_send helpers (no real Bot API calls)."""

from __future__ import annotations

import unittest
from unittest import mock

from scripts import telegram_send as tg


class TelegramSendTests(unittest.TestCase):
    def test_dry_run_prints_without_env(self) -> None:
        with mock.patch("builtins.print") as mock_print:
            tg.send_message("<b>test</b>", dry_run=True)
        mock_print.assert_called_once_with("<b>test</b>")

    def test_send_posts_html(self) -> None:
        with (
            mock.patch.object(
                tg,
                "require_telegram_config",
                return_value=("fake-token", "12345"),
            ),
            mock.patch("scripts.telegram_send.requests.post") as mock_post,
        ):
            mock_post.return_value.ok = True
            tg.send_message("<b>hello</b>", dry_run=False)
        mock_post.assert_called_once()
        _args, kwargs = mock_post.call_args
        self.assertIn("fake-token", _args[0])
        payload = kwargs["json"]
        self.assertEqual(payload["chat_id"], "12345")
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertEqual(payload["text"], "<b>hello</b>")

    def test_main_dry_run(self) -> None:
        with (
            mock.patch.object(tg, "send_message") as mock_send,
            mock.patch.object(
                tg.sys,
                "argv",
                ["telegram_send.py", "ping", "--dry-run"],
            ),
        ):
            tg.main(["ping", "--dry-run"])
        mock_send.assert_called_once_with("ping", dry_run=True)


if __name__ == "__main__":
    unittest.main()