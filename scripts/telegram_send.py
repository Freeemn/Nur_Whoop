"""Send a message to Telegram via Bot API (HTML parse_mode)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import requests

from scripts.whoop_client import load_env

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def require_telegram_config() -> tuple[str, str]:
    env = load_env()
    token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = env.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print(
            "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set in "
            "~/.config/whoop/env or .whoop/env (see README).",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return token, chat_id


def send_message(text: str, *, dry_run: bool = False) -> None:
    """Post HTML text to the configured chat, or print when dry_run."""
    if dry_run:
        print(text)
        return
    token, chat_id = require_telegram_config()
    url = TELEGRAM_API.format(token=token)
    response = requests.post(
        url,
        json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=60,
    )
    if not response.ok:
        print(
            f"Telegram sendMessage failed ({response.status_code}): {response.text}",
            file=sys.stderr,
        )
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Send HTML message via Telegram bot.")
    parser.add_argument(
        "message",
        nargs="?",
        default="",
        help="Message body (HTML). If omitted, read stdin.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print message to stdout instead of calling Telegram API.",
    )
    args = parser.parse_args(argv)
    body = args.message if args.message else sys.stdin.read()
    body = body.strip()
    if not body:
        print("Empty message.", file=sys.stderr)
        raise SystemExit(2)
    send_message(body, dry_run=args.dry_run)


if __name__ == "__main__":
    main()