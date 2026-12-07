"""Redirect URI resolution (no network)."""

from __future__ import annotations

import os
import unittest
from unittest import mock

import scripts.whoop_oauth as oauth


class RedirectUriTests(unittest.TestCase):
    def test_default_redirect_uri(self) -> None:
        with mock.patch.object(oauth, "load_env", return_value={}):
            self.assertEqual(
                oauth.get_redirect_uri(),
                "http://127.0.0.1:8765/callback",
            )

    def test_override_from_env_file(self) -> None:
        with mock.patch.object(
            oauth,
            "load_env",
            return_value={"WHOOP_REDIRECT_URI": "http://localhost:8765/callback"},
        ):
            self.assertEqual(
                oauth.get_redirect_uri(),
                "http://localhost:8765/callback",
            )

    def test_listen_target_parses_default(self) -> None:
        host, port, path = oauth._listen_target("http://127.0.0.1:8765/callback")
        self.assertEqual((host, port, path), ("127.0.0.1", 8765, "/callback"))


    def test_stale_whoop_oauth_detection(self) -> None:
        with mock.patch.object(oauth, "_process_uid", return_value=os.getuid()), mock.patch.object(
            oauth, "_process_command",
            return_value="/usr/bin/python scripts/whoop_oauth.py",
        ):
            self.assertTrue(oauth._is_stale_whoop_oauth_process(9999))

    def test_other_process_not_stale(self) -> None:
        with mock.patch.object(oauth, "_process_uid", return_value=os.getuid()), mock.patch.object(
            oauth, "_process_command", return_value="node server.js",
        ):
            self.assertFalse(oauth._is_stale_whoop_oauth_process(9999))


if __name__ == "__main__":
    unittest.main()