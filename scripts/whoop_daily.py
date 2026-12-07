"""Daily WHOOP summary: local files + optional Telegram."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts import formatters as fmt
from scripts.telegram_send import send_message
from scripts.whoop_client import MSK, fetch_day, fetch_week, require_oauth_credentials

DATA_DIR = Path.home() / "whoop-data"
DAILY_DIR = DATA_DIR / "daily"
LATEST_JSON = DATA_DIR / "latest.json"
ROLLING_MD = DATA_DIR / "rolling-7d.md"
CURSOR_AGENT_BRIEF = DATA_DIR / "cursor-agent-brief.md"


def today_msk() -> date:
    return datetime.now(MSK).date()


def default_anchor_msk() -> date:
    """MSK calendar day for scheduled runs without --date (prior day digest)."""
    return today_msk() - timedelta(days=1)


def monday_on_or_before(d: date) -> date:
    return d - timedelta(days=d.weekday())


def parse_date_arg(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise SystemExit(f"Invalid --date {text!r} (use YYYY-MM-DD)") from exc


def rolling_window(anchor: date) -> list[date]:
    return [anchor - timedelta(days=offset) for offset in range(6, -1, -1)]


def fetch_rolling_bundles(anchor: date, anchor_bundle: dict) -> list[dict]:
    bundles: list[dict] = []
    for day in rolling_window(anchor):
        if day == anchor:
            bundles.append(anchor_bundle)
        else:
            bundles.append(fetch_day(day))
    return bundles


def write_outputs(
    anchor: date,
    anchor_bundle: dict,
    rolling_bundles: list[dict],
    *,
    dry_run: bool,
) -> None:
    daily_path = DAILY_DIR / f"{anchor.isoformat()}.md"
    daily_text = fmt.daily_markdown(anchor_bundle)
    rolling_text = fmt.rolling_7d_markdown(rolling_bundles)
    latest_text = json.dumps(anchor_bundle, indent=2) + "\n"
    brief_text = fmt.cursor_agent_brief(
        anchor_bundle, daily_path, dry_run=dry_run
    )

    if dry_run:
        print(f"[dry-run] would write {daily_path}")
        print(daily_text)
        print(f"[dry-run] would write {LATEST_JSON}")
        print(f"[dry-run] would write {ROLLING_MD}")
        print(rolling_text)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CURSOR_AGENT_BRIEF.write_text(brief_text, encoding="utf-8")
        print(f"[dry-run] wrote {CURSOR_AGENT_BRIEF} (prefixed preview)")
        return

    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    daily_path.write_text(daily_text, encoding="utf-8")
    LATEST_JSON.write_text(latest_text, encoding="utf-8")
    ROLLING_MD.write_text(rolling_text, encoding="utf-8")
    CURSOR_AGENT_BRIEF.write_text(brief_text, encoding="utf-8")


def run(
    *,
    anchor: date,
    week_mode: bool,
    dry_run: bool,
    no_telegram: bool,
) -> None:
    require_oauth_credentials()
    anchor_bundle = fetch_day(anchor)
    rolling_bundles = fetch_rolling_bundles(anchor, anchor_bundle)

    write_outputs(anchor, anchor_bundle, rolling_bundles, dry_run=dry_run)

    if no_telegram:
        return

    send_message(fmt.daily_html(anchor_bundle), dry_run=dry_run)

    send_week = week_mode or anchor.weekday() == 6
    if send_week:
        monday = monday_on_or_before(anchor)
        week_bundle = fetch_week(monday)
        send_message(fmt.week_html(week_bundle), dry_run=dry_run)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Fetch WHOOP day summary, write ~/whoop-data/, optional Telegram."
    )
    parser.add_argument(
        "--date",
        metavar="YYYY-MM-DD",
        help="MSK calendar day (default: yesterday in Europe/Moscow).",
    )
    parser.add_argument(
        "--week",
        action="store_true",
        help="Also send Mon–Sun week table to Telegram.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not write files; print Telegram bodies to stdout.",
    )
    parser.add_argument(
        "--no-telegram",
        action="store_true",
        help="Skip Telegram (files only).",
    )
    args = parser.parse_args(argv)

    anchor = parse_date_arg(args.date) if args.date else default_anchor_msk()
    try:
        run(
            anchor=anchor,
            week_mode=args.week,
            dry_run=args.dry_run,
            no_telegram=args.no_telegram,
        )
    except KeyboardInterrupt:
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()