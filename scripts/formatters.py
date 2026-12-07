"""Format WHOOP day bundles for Telegram (HTML) and local markdown files."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

MSK = ZoneInfo("Europe/Moscow")


def _main_sleep(sleeps: list[dict[str, Any]]) -> dict[str, Any] | None:
    scored = [s for s in sleeps if not s.get("nap") and s.get("score_state") == "SCORED"]
    pool = scored or [s for s in sleeps if not s.get("nap")] or sleeps
    if not pool:
        return None
    return max(pool, key=lambda s: s.get("end") or "")


def _main_recovery(recoveries: list[dict[str, Any]]) -> dict[str, Any] | None:
    scored = [r for r in recoveries if r.get("score_state") == "SCORED"]
    pool = scored or recoveries
    if not pool:
        return None
    return max(pool, key=lambda r: r.get("created_at") or "")


def _recovery_pct(recovery: dict[str, Any] | None) -> int | None:
    if not recovery:
        return None
    score = recovery.get("score") or {}
    val = score.get("recovery_score")
    return int(val) if val is not None else None


def _sleep_perf(sleep: dict[str, Any] | None) -> int | None:
    if not sleep:
        return None
    score = sleep.get("score") or {}
    val = score.get("sleep_performance_percentage")
    return int(val) if val is not None else None


def _strain_day(cycles: list[dict[str, Any]]) -> float | None:
    if not cycles:
        return None
    cycle = max(cycles, key=lambda c: c.get("end") or "")
    score = cycle.get("score") or {}
    val = score.get("strain")
    return float(val) if val is not None else None


def _workout_lines(workouts: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for w in sorted(workouts, key=lambda x: x.get("start") or ""):
        sport = w.get("sport_name") or "activity"
        score = w.get("score") or {}
        strain = score.get("strain")
        if strain is not None:
            lines.append(f"{sport} (strain {strain:.1f})")
        else:
            lines.append(str(sport))
    return lines


def daily_html(bundle: dict[str, Any]) -> str:
    """Compact HTML summary for Telegram."""
    day = html.escape(str(bundle.get("date", "?")))
    sleep = _main_sleep(bundle.get("sleep") or [])
    recovery = _main_recovery(bundle.get("recovery") or [])
    rec = _recovery_pct(recovery)
    perf = _sleep_perf(sleep)
    strain = _strain_day(bundle.get("cycles") or [])
    workouts = _workout_lines(bundle.get("workouts") or [])

    parts = [f"<b>WHOOP {day}</b> (MSK)"]
    metrics: list[str] = []
    if rec is not None:
        metrics.append(f"Recovery {rec}%")
    if perf is not None:
        metrics.append(f"Sleep {perf}%")
    if strain is not None:
        metrics.append(f"Strain {strain:.1f}")
    if metrics:
        parts.append(html.escape(" · ".join(metrics)))

    if workouts:
        parts.append("<b>Workouts</b>")
        parts.extend(html.escape(line) for line in workouts)
    elif bundle.get("workouts") is not None:
        parts.append(html.escape("No workouts recorded."))

    return "\n".join(parts)


def daily_markdown(bundle: dict[str, Any]) -> str:
    """Markdown summary for local files under ~/whoop-data/."""
    day = bundle.get("date", "?")
    sleep = _main_sleep(bundle.get("sleep") or [])
    recovery = _main_recovery(bundle.get("recovery") or [])
    rec = _recovery_pct(recovery)
    perf = _sleep_perf(sleep)
    strain = _strain_day(bundle.get("cycles") or [])
    workouts = _workout_lines(bundle.get("workouts") or [])

    lines = [f"# WHOOP {day} (Europe/Moscow)", ""]
    if rec is not None:
        lines.append(f"- Recovery: **{rec}%**")
    if perf is not None:
        lines.append(f"- Sleep performance: **{perf}%**")
    if strain is not None:
        lines.append(f"- Day strain: **{strain:.1f}**")
    if not any(x.startswith("- Recovery") or x.startswith("- Sleep") for x in lines):
        lines.append("- _No scored recovery/sleep in window._")

    lines.append("")
    lines.append("## Workouts")
    if workouts:
        lines.extend(f"- {w}" for w in workouts)
    else:
        lines.append("- _None_")

    lines.append("")
    return "\n".join(lines)


def _parse_utc_instant(raw: str) -> datetime | None:
    if not raw:
        return None
    text = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _records_on_msk_day(
    records: list[dict[str, Any]], day: date, time_field: str
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for record in records:
        instant = _parse_utc_instant(str(record.get(time_field) or ""))
        if instant and instant.astimezone(MSK).date() == day:
            out.append(record)
    return out


def _day_bundle_from_week(week_bundle: dict[str, Any], day: date) -> dict[str, Any]:
    return {
        "date": day.isoformat(),
        "timezone": week_bundle.get("timezone", "Europe/Moscow"),
        "sleep": _records_on_msk_day(week_bundle.get("sleep") or [], day, "end"),
        "recovery": _records_on_msk_day(
            week_bundle.get("recovery") or [], day, "created_at"
        ),
        "cycles": _records_on_msk_day(week_bundle.get("cycles") or [], day, "end"),
        "workouts": _records_on_msk_day(week_bundle.get("workouts") or [], day, "start"),
    }


def _metric_cell(val: int | float | None, *, suffix: str = "") -> str:
    if val is None:
        return "—"
    if isinstance(val, float):
        return f"{val:.1f}{suffix}"
    return f"{val}{suffix}"


def week_html(week_bundle: dict[str, Any]) -> str:
    """Extended Mon–Sun table for Telegram (HTML)."""
    start_s = week_bundle.get("start")
    if not start_s:
        return "<b>WHOOP week</b>\n(no week start)"
    start_day = date.fromisoformat(str(start_s))
    end_day = start_day + timedelta(days=6)
    header = (
        f"<b>WHOOP week</b> {html.escape(start_day.isoformat())}"
        f" – {html.escape(end_day.isoformat())} (MSK)"
    )
    day_names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    rows: list[str] = [header, ""]
    for offset in range(7):
        day = start_day + timedelta(days=offset)
        mini = _day_bundle_from_week(week_bundle, day)
        sleep = _main_sleep(mini.get("sleep") or [])
        recovery = _main_recovery(mini.get("recovery") or [])
        rec = _recovery_pct(recovery)
        perf = _sleep_perf(sleep)
        strain = _strain_day(mini.get("cycles") or [])
        label = f"{day_names[offset]} {day.strftime('%m-%d')}"
        cells = [
            _metric_cell(rec, suffix="%"),
            _metric_cell(perf, suffix="%"),
            _metric_cell(strain),
        ]
        line = f"<b>{html.escape(label)}</b>: " + html.escape(" · ".join(cells))
        rows.append(line)
    return "\n".join(rows)


def rolling_7d_markdown(bundles: list[dict[str, Any]]) -> str:
    """Markdown table for the last seven daily bundles (oldest → newest)."""
    if not bundles:
        return "# WHOOP rolling 7 days\n\n_No data._\n"
    anchor = bundles[-1].get("date", "?")
    lines = [f"# WHOOP rolling 7 days (through {anchor})", "", "| Date | Recovery | Sleep | Strain |", "| --- | ---: | ---: | ---: |"]
    for bundle in bundles:
        day = bundle.get("date", "?")
        sleep = _main_sleep(bundle.get("sleep") or [])
        recovery = _main_recovery(bundle.get("recovery") or [])
        rec = _recovery_pct(recovery)
        perf = _sleep_perf(sleep)
        strain = _strain_day(bundle.get("cycles") or [])
        lines.append(
            f"| {day} | {_metric_cell(rec, suffix='%')} | {_metric_cell(perf, suffix='%')} | {_metric_cell(strain)} |"
        )
    lines.append("")
    return "\n".join(lines)