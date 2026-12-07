---
name: whoop-daily
description: Answer questions from local WHOOP daily sync files (Europe/Moscow). Use when the user asks about recovery, sleep, strain, workouts, or rolling trends from Nur_Whoop — read ~/whoop-data only; never call the WHOOP API from chat.
---

# WHOOP daily (local files)

Personal WHOOP summaries are written by `scripts/whoop_daily.py` in the **Nur_Whoop** repo. The agent reads **cached files only**.

## Timezone

- Calendar day and summaries: **Europe/Moscow (MSK)**.
- When comparing dates or “today”, use MSK, not the machine default unless it is already Moscow.

## Do not

- Call the WHOOP API, `whoop_client`, `whoop_oauth`, or `fetch_day` / `fetch_week` from chat.
- Read or print `~/.config/whoop/env`, `.whoop/env`, or `tokens.json` (secrets).
- Suggest committing credentials or token files.

## Read these paths

| File | Role |
|------|------|
| `~/whoop-data/cursor-agent-brief.md` | **Read first** — compact brief for the last sync (MSK day, recovery, sleep, strain, path to daily md) |
| `~/whoop-data/daily/YYYY-MM-DD.md` | Human-readable markdown for one MSK day |
| `~/whoop-data/rolling-7d.md` | Table of recovery / sleep % / strain for last 7 days |
| `~/whoop-data/latest.json` | Raw API bundle for the most recent sync day |
| `~/whoop-data/sync.log` | launchd job stdout/stderr (if scheduling is enabled) |

For Cursor Project **«Спорт»** setup (self-hosted Mac worker, custom instructions): `Nur_Whoop/docs/cursor-agent-sport.md`.

Repo (for context, not for live API in chat): `/Users/husnullinilnur2/PycharmProjects/Nur_Whoop`.

## How to answer

1. Start with `cursor-agent-brief.md`; then open `daily/YYYY-MM-DD.md` for detail or `rolling-7d.md` for trends.
2. If files are missing, tell the user to run `python scripts/whoop_daily.py` (or wait for launchd) — do not fetch WHOOP yourself.
3. Note that **day strain/calories** come from WHOOP **physiological cycle**, not always midnight–midnight MSK.
4. **RHR** for sleep context is on **recovery**, not sleep JSON.

## Manual refresh (user terminal only)

```bash
cd /Users/husnullinilnur2/PycharmProjects/Nur_Whoop
source .venv/bin/activate
python scripts/whoop_daily.py
```

Install this file by copying to `~/.cursor/skills/whoop-daily/SKILL.md` (create the directory if needed).