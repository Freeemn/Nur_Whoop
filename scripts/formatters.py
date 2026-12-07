"""Format WHOOP day bundles for Telegram (HTML) and local markdown files."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

MSK = ZoneInfo("Europe/Moscow")
KJ_PER_KCAL = 4.184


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


def _main_cycle(cycles: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not cycles:
        return None
    return max(cycles, key=lambda c: c.get("end") or "")


def _ms_to_duration_hm(ms: int | float | None) -> str | None:
    if ms is None:
        return None
    total_min = int(round(float(ms) / 60_000))
    hours, minutes = divmod(total_min, 60)
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


def _kj_to_kcal(kilojoule: float | None) -> int | None:
    if kilojoule is None:
        return None
    return int(round(float(kilojoule) / KJ_PER_KCAL))


def _duration_between(start: str | None, end: str | None) -> str | None:
    start_dt = _parse_utc_instant(str(start or ""))
    end_dt = _parse_utc_instant(str(end or ""))
    if not start_dt or not end_dt or end_dt <= start_dt:
        return None
    delta_ms = (end_dt - start_dt).total_seconds() * 1000
    return _ms_to_duration_hm(delta_ms)


def _recovery_pct(recovery: dict[str, Any] | None) -> int | None:
    if not recovery:
        return None
    score = recovery.get("score") or {}
    val = score.get("recovery_score")
    return int(val) if val is not None else None


def _recovery_hrv(recovery: dict[str, Any] | None) -> float | None:
    if not recovery:
        return None
    score = recovery.get("score") or {}
    val = score.get("hrv_rmssd_milli")
    return float(val) if val is not None else None


def _recovery_rhr(recovery: dict[str, Any] | None) -> int | None:
    if not recovery:
        return None
    score = recovery.get("score") or {}
    val = score.get("resting_heart_rate")
    return int(round(val)) if val is not None else None


def _sleep_perf(sleep: dict[str, Any] | None) -> int | None:
    if not sleep:
        return None
    score = sleep.get("score") or {}
    val = score.get("sleep_performance_percentage")
    return int(val) if val is not None else None


def _sleep_stage_summary(sleep: dict[str, Any] | None) -> dict[str, Any]:
    if not sleep:
        return {}
    score = sleep.get("score") or {}
    stages = score.get("stage_summary")
    return stages if isinstance(stages, dict) else {}


def _sleep_asleep_ms(stages: dict[str, Any]) -> int | None:
    if not stages:
        return None
    keys = (
        "total_light_sleep_time_milli",
        "total_slow_wave_sleep_time_milli",
        "total_rem_sleep_time_milli",
    )
    if not any(stages.get(k) is not None for k in keys):
        return None
    total = sum(int(stages.get(k) or 0) for k in keys)
    return total if total > 0 else None


def _cycle_strain(cycle: dict[str, Any] | None) -> float | None:
    if not cycle:
        return None
    score = cycle.get("score") or {}
    val = score.get("strain")
    return float(val) if val is not None else None


def _cycle_energy_kcal(cycle: dict[str, Any] | None) -> int | None:
    if not cycle:
        return None
    score = cycle.get("score") or {}
    return _kj_to_kcal(score.get("kilojoule"))


def _cycle_hr(cycle: dict[str, Any] | None) -> tuple[int | None, int | None]:
    if not cycle:
        return None, None
    score = cycle.get("score") or {}
    avg = score.get("average_heart_rate")
    mx = score.get("max_heart_rate")
    avg_i = int(round(avg)) if avg is not None else None
    mx_i = int(round(mx)) if mx is not None else None
    return avg_i, mx_i


def _workout_detail_lines(workouts: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for w in sorted(workouts, key=lambda x: x.get("start") or ""):
        sport = w.get("sport_name") or "activity"
        score = w.get("score") or {}
        parts: list[str] = [sport]
        duration = _duration_between(w.get("start"), w.get("end"))
        if duration:
            parts.append(duration)
        strain = score.get("strain")
        if strain is not None:
            parts.append(f"strain {float(strain):.1f}")
        avg_hr = score.get("average_heart_rate")
        max_hr = score.get("max_heart_rate")
        if avg_hr is not None or max_hr is not None:
            hr_bits: list[str] = []
            if avg_hr is not None:
                hr_bits.append(f"avg {int(round(avg_hr))}")
            if max_hr is not None:
                hr_bits.append(f"max {int(round(max_hr))}")
            parts.append(" ".join(hr_bits) + " bpm")
        kcal = _kj_to_kcal(score.get("kilojoule"))
        if kcal is not None:
            parts.append(f"{kcal} kcal")
        if len(parts) == 1 and w.get("score_state") not in (None, "SCORED"):
            parts.append(f"({w.get('score_state', 'no score')})")
        lines.append(" · ".join(parts))
    return lines


def _fmt_hrv(ms: float | None) -> str | None:
    if ms is None:
        return None
    return f"{ms:.0f} ms" if ms >= 10 else f"{ms:.1f} ms"


def daily_html(bundle: dict[str, Any]) -> str:
    """Compact HTML summary for Telegram."""
    day = html.escape(str(bundle.get("date", "?")))
    sleep = _main_sleep(bundle.get("sleep") or [])
    recovery = _main_recovery(bundle.get("recovery") or [])
    cycle = _main_cycle(bundle.get("cycles") or [])
    stages = _sleep_stage_summary(sleep)
    asleep = _sleep_asleep_ms(stages)

    parts = [f"<b>WHOOP {day}</b> (MSK)"]

    rec_bits: list[str] = []
    rec_pct = _recovery_pct(recovery)
    if rec_pct is not None:
        rec_bits.append(f"{rec_pct}%")
    hrv = _fmt_hrv(_recovery_hrv(recovery))
    if hrv:
        rec_bits.append(f"HRV {hrv}")
    rhr = _recovery_rhr(recovery)
    if rhr is not None:
        rec_bits.append(f"RHR {rhr} bpm")
    if rec_bits:
        parts.append("<b>Recovery</b>")
        parts.append(html.escape(" · ".join(rec_bits)))

    sleep_bits: list[str] = []
    perf = _sleep_perf(sleep)
    if perf is not None:
        sleep_bits.append(f"{perf}%")
    if asleep is not None:
        hm = _ms_to_duration_hm(asleep)
        if hm:
            sleep_bits.append(f"{hm} asleep")
    deep = stages.get("total_slow_wave_sleep_time_milli")
    rem = stages.get("total_rem_sleep_time_milli")
    if deep is not None:
        d = _ms_to_duration_hm(deep)
        if d:
            sleep_bits.append(f"deep {d}")
    if rem is not None:
        r = _ms_to_duration_hm(rem)
        if r:
            sleep_bits.append(f"REM {r}")
    score = (sleep or {}).get("score") or {}
    rr = score.get("respiratory_rate")
    if rr is not None:
        sleep_bits.append(f"RR {float(rr):.1f}")
    if sleep_bits:
        parts.append("<b>Sleep</b>")
        parts.append(html.escape(" · ".join(sleep_bits)))

    day_bits: list[str] = []
    strain = _cycle_strain(cycle)
    if strain is not None:
        day_bits.append(f"strain {strain:.1f}")
    kcal = _cycle_energy_kcal(cycle)
    if kcal is not None:
        day_bits.append(f"{kcal} kcal")
    avg_hr, max_hr = _cycle_hr(cycle)
    if avg_hr is not None:
        day_bits.append(f"avg {avg_hr} bpm")
    if max_hr is not None:
        day_bits.append(f"max {max_hr} bpm")
    if day_bits:
        parts.append("<b>Day</b> (physiological cycle)")
        parts.append(html.escape(" · ".join(day_bits)))

    workouts = _workout_detail_lines(bundle.get("workouts") or [])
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
    cycle = _main_cycle(bundle.get("cycles") or [])
    stages = _sleep_stage_summary(sleep)
    asleep = _sleep_asleep_ms(stages)
    workouts = _workout_detail_lines(bundle.get("workouts") or [])

    lines = [f"# WHOOP {day} (Europe/Moscow)", ""]

    lines.append("## Recovery")
    rec_pct = _recovery_pct(recovery)
    if rec_pct is not None:
        lines.append(f"- Score: **{rec_pct}%**")
    hrv = _recovery_hrv(recovery)
    if hrv is not None:
        lines.append(f"- HRV (RMSSD): **{_fmt_hrv(hrv)}**")
    rhr = _recovery_rhr(recovery)
    if rhr is not None:
        lines.append(f"- Resting heart rate: **{rhr} bpm**")
    rec_score = (recovery or {}).get("score") or {}
    if rec_score.get("spo2_percentage") is not None:
        lines.append(f"- SpO₂: **{float(rec_score['spo2_percentage']):.1f}%**")
    if rec_pct is None and hrv is None and rhr is None:
        lines.append("- _No scored recovery in window._")

    lines.append("")
    lines.append("## Sleep (main night)")
    perf = _sleep_perf(sleep)
    if perf is not None:
        lines.append(f"- Performance: **{perf}%**")
    if asleep is not None:
        lines.append(f"- Time asleep: **{_ms_to_duration_hm(asleep)}**")
    if stages.get("total_slow_wave_sleep_time_milli") is not None:
        lines.append(
            f"- Deep (SWS): **{_ms_to_duration_hm(stages['total_slow_wave_sleep_time_milli'])}**"
        )
    if stages.get("total_rem_sleep_time_milli") is not None:
        lines.append(
            f"- REM: **{_ms_to_duration_hm(stages['total_rem_sleep_time_milli'])}**"
        )
    sleep_score = (sleep or {}).get("score") or {}
    if sleep_score.get("respiratory_rate") is not None:
        lines.append(
            f"- Respiratory rate: **{float(sleep_score['respiratory_rate']):.1f}** /min"
        )
    if sleep_score.get("sleep_efficiency_percentage") is not None:
        lines.append(
            f"- Efficiency: **{float(sleep_score['sleep_efficiency_percentage']):.0f}%**"
        )
    if perf is None and asleep is None:
        lines.append("- _No scored main sleep in window._")
    lines.append(
        "- RHR during sleep: see **Recovery** (WHOOP exposes RHR on recovery, not sleep)."
    )

    lines.append("")
    lines.append("## Day (physiological cycle)")
    strain = _cycle_strain(cycle)
    if strain is not None:
        lines.append(f"- Strain: **{strain:.1f}**")
    kcal = _cycle_energy_kcal(cycle)
    if kcal is not None:
        lines.append(f"- Energy: **{kcal} kcal** (from cycle kilojoules)")
    avg_hr, max_hr = _cycle_hr(cycle)
    if avg_hr is not None:
        lines.append(f"- Average HR: **{avg_hr} bpm**")
    if max_hr is not None:
        lines.append(f"- Max HR: **{max_hr} bpm**")
    if strain is None and kcal is None:
        lines.append("- _No scored cycle in MSK window._")

    lines.append("")
    lines.append("## Workouts")
    if workouts:
        lines.extend(f"- {w}" for w in workouts)
    else:
        lines.append("- _None_")

    lines.append("")
    return "\n".join(lines)


def cursor_agent_brief(
    bundle: dict[str, Any],
    daily_md_path: Path | str,
    *,
    dry_run: bool = False,
) -> str:
    """Compact markdown for Cursor agents (~2 KB); one screen before full daily file."""
    day = bundle.get("date", "?")
    sleep = _main_sleep(bundle.get("sleep") or [])
    recovery = _main_recovery(bundle.get("recovery") or [])
    cycle = _main_cycle(bundle.get("cycles") or [])
    stages = _sleep_stage_summary(sleep)
    asleep = _sleep_asleep_ms(stages)
    workouts = _workout_detail_lines(bundle.get("workouts") or [])
    daily_path = Path(daily_md_path)

    lines: list[str] = []
    if dry_run:
        lines.append("> **[dry-run]** Preview only; rerun `whoop_daily` without `--dry-run` for live cache.")
        lines.append("")

    lines.extend(
        [
            f"# WHOOP agent brief — {day} (Europe/Moscow)",
            "",
            "Read this file first; open the daily markdown for detail.",
            "",
            f"- **MSK day:** {day}",
            f"- **Full daily:** `{daily_path.expanduser()}`",
            f"- **Rolling 7d:** `~/whoop-data/rolling-7d.md`",
            f"- **Raw bundle:** `~/whoop-data/latest.json`",
            "",
        ]
    )

    rec_pct = _recovery_pct(recovery)
    hrv = _fmt_hrv(_recovery_hrv(recovery))
    rhr = _recovery_rhr(recovery)
    rec_line = " · ".join(
        p
        for p in (
            f"score {rec_pct}%" if rec_pct is not None else None,
            f"HRV {hrv}" if hrv else None,
            f"RHR {rhr} bpm" if rhr is not None else None,
        )
        if p
    )
    lines.append(f"**Recovery:** {rec_line or '—'}")
    lines.append("")

    perf = _sleep_perf(sleep)
    sleep_bits: list[str] = []
    if perf is not None:
        sleep_bits.append(f"performance {perf}%")
    if asleep is not None:
        hm = _ms_to_duration_hm(asleep)
        if hm:
            sleep_bits.append(f"asleep {hm}")
    deep = stages.get("total_slow_wave_sleep_time_milli")
    rem = stages.get("total_rem_sleep_time_milli")
    if deep is not None:
        d = _ms_to_duration_hm(deep)
        if d:
            sleep_bits.append(f"deep {d}")
    if rem is not None:
        r = _ms_to_duration_hm(rem)
        if r:
            sleep_bits.append(f"REM {r}")
    lines.append(f"**Sleep (main night):** {' · '.join(sleep_bits) if sleep_bits else '—'}")
    lines.append("(RHR lives on recovery, not sleep JSON.)")
    lines.append("")

    strain = _cycle_strain(cycle)
    kcal = _cycle_energy_kcal(cycle)
    day_bits: list[str] = []
    if strain is not None:
        day_bits.append(f"strain {strain:.1f}")
    if kcal is not None:
        day_bits.append(f"{kcal} kcal")
    lines.append(
        f"**Day (physiological cycle):** {' · '.join(day_bits) if day_bits else '—'}"
    )
    lines.append("")

    if workouts:
        lines.append("**Workouts:**")
        lines.extend(f"- {w}" for w in workouts)
    else:
        lines.append("**Workouts:** none recorded")
    lines.append("")

    lines.append(
        "_Agent rules: read `~/whoop-data/` only; never call WHOOP API; use self-hosted Mac worker for live files._"
    )
    lines.append("")

    text = "\n".join(lines)
    max_len = 2048
    if len(text.encode("utf-8")) > max_len:
        text = text.encode("utf-8")[: max_len - 3].decode("utf-8", errors="ignore") + "..."
    return text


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


def _strain_day(cycles: list[dict[str, Any]]) -> float | None:
    return _cycle_strain(_main_cycle(cycles))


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
    lines = [
        f"# WHOOP rolling 7 days (through {anchor})",
        "",
        "| Date | Recovery | Sleep | Strain |",
        "| --- | ---: | ---: | ---: |",
    ]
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