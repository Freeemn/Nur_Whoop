"""Unit tests for env parsing (no network or secrets)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scripts.whoop_client as wc


class ParseEnvFileTests(unittest.TestCase):
    def test_skips_comments_and_blanks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "env"
            path.write_text(
                "# comment\n"
                "\n"
                "WHOOP_CLIENT_ID=id123\n"
                "WHOOP_CLIENT_SECRET='secret'\n",
                encoding="utf-8",
            )
            got = wc._parse_env_file(path)
            self.assertEqual(got["WHOOP_CLIENT_ID"], "id123")
            self.assertEqual(got["WHOOP_CLIENT_SECRET"], "secret")

    def test_double_quoted_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "env"
            path.write_text(
                'WHOOP_CLIENT_ID="id-with-dashes"\n'
                'WHOOP_CLIENT_SECRET="sec"\n',
                encoding="utf-8",
            )
            got = wc._parse_env_file(path)
            self.assertEqual(got["WHOOP_CLIENT_ID"], "id-with-dashes")
            self.assertEqual(got["WHOOP_CLIENT_SECRET"], "sec")

    def test_single_quoted_all_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "env"
            path.write_text(
                "WHOOP_CLIENT_ID='cid'\n"
                "WHOOP_CLIENT_SECRET='csecret'\n"
                "TELEGRAM_BOT_TOKEN='tbot'\n"
                "TELEGRAM_CHAT_ID='12345'\n",
                encoding="utf-8",
            )
            got = wc._parse_env_file(path)
            self.assertEqual(got["WHOOP_CLIENT_ID"], "cid")
            self.assertEqual(got["WHOOP_CLIENT_SECRET"], "csecret")
            self.assertEqual(got["TELEGRAM_BOT_TOKEN"], "tbot")
            self.assertEqual(got["TELEGRAM_CHAT_ID"], "12345")

    def test_unquoted_unchanged(self) -> None:
        self.assertEqual(wc._strip_surrounding_quotes("plain"), "plain")
        self.assertEqual(wc._strip_surrounding_quotes("  spaced  "), "spaced")

    def test_mismatched_quotes_left_as_is(self) -> None:
        self.assertEqual(wc._strip_surrounding_quotes("'only-open"), "'only-open")

    def test_utf8_bom_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "env"
            path.write_bytes(
                b"\xef\xbb\xbfWHOOP_CLIENT_ID=bom_id\nWHOOP_CLIENT_SECRET=sec\n"
            )
            got = wc._parse_env_file(path)
            self.assertEqual(got["WHOOP_CLIENT_ID"], "bom_id")

    def test_export_prefix_and_crlf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "env"
            path.write_text(
                "export WHOOP_CLIENT_ID=cid\r\nWHOOP_CLIENT_SECRET=csec\r\n",
                encoding="utf-8",
            )
            got = wc._parse_env_file(path)
            self.assertEqual(got["WHOOP_CLIENT_ID"], "cid")
            self.assertEqual(got["WHOOP_CLIENT_SECRET"], "csec")

    def test_resolve_env_repo_whoop_before_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_env = root / ".whoop" / "env"
            repo_env.parent.mkdir(parents=True)
            repo_env.write_text(
                "WHOOP_CLIENT_ID=x\nWHOOP_CLIENT_SECRET=y\n", encoding="utf-8"
            )
            home_env = root / "home" / "env"
            home_env.parent.mkdir(parents=True)
            home_env.write_text("WHOOP_CLIENT_ID=home\n", encoding="utf-8")
            with mock.patch.object(wc, "_REPO_ROOT", root), mock.patch.object(
                wc, "ENV_FILE", home_env
            ), mock.patch.object(wc, "ENV_FILE_ALT", root / "home" / ".env"):
                got = wc.resolve_env_file()
                self.assertIsNotNone(got)
                assert got is not None
                self.assertEqual(got.resolve(), repo_env.resolve())

    def test_resolve_env_whoop_env_file_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "custom.env"
            custom.write_text("WHOOP_CLIENT_ID=c\nWHOOP_CLIENT_SECRET=s\n", encoding="utf-8")
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / ".whoop").mkdir()
            (root / ".whoop" / "env").write_text("WHOOP_CLIENT_ID=repo\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"WHOOP_ENV_FILE": str(custom)}), mock.patch.object(
                wc, "_REPO_ROOT", root
            ):
                got = wc.resolve_env_file()
                self.assertIsNotNone(got)
                assert got is not None
                self.assertEqual(got.resolve(), custom.resolve())

    def test_credential_check_missing_file(self) -> None:
        with mock.patch.object(wc, "ENV_FILE", Path("/nonexistent/env")), mock.patch.object(
            wc, "ENV_FILE_ALT", Path("/nonexistent/.env")
        ):
            c = wc.credential_check()
        self.assertFalse(c["credentials_ok"])
        self.assertIn("WHOOP_CLIENT_ID", c["missing_keys"])

    def test_env_overrides_file(self) -> None:
        with mock.patch.object(wc, "ENV_FILE", Path("/nonexistent/env")):
            with mock.patch.dict(
                os.environ,
                {"WHOOP_CLIENT_ID": "from_env", "WHOOP_CLIENT_SECRET": "sec"},
                clear=False,
            ):
                merged = wc.load_env()
        self.assertEqual(merged["WHOOP_CLIENT_ID"], "from_env")
        self.assertEqual(merged["WHOOP_CLIENT_SECRET"], "sec")


if __name__ == "__main__":
    unittest.main()