# Personal WHOOP Sync

Private, non-commercial integration with the [WHOOP API](https://developer.whoop.com/)
for personal summaries (optional Telegram, local files).

This repository hosts the **privacy policy** required for the WHOOP OAuth app:

- [Privacy Policy](https://freeemn.github.io/Nur_Whoop/privacy.html) (root `privacy.html` for GitHub Pages)

Application source lives here; **credentials and tokens are never committed** (see `.env.example`, `.gitignore`).

## Layout (scaffold)

| Path | Purpose |
|------|---------|
| `scripts/` | OAuth (`whoop_oauth.py`), API client (`whoop_client.py`), daily sync (`whoop_daily.py`), Telegram (`telegram_send.py`) |
| `launchd/` | macOS `LaunchAgent` plist (`com.freeemn.nur-whoop-daily.plist`) |
| `docs/cursor-skill-whoop-daily/` | Cursor skill template (copy to `~/.cursor/skills/`) |
| `docs/cursor-agent-sport.md` | How Cursor Project «Спорт» reads `~/whoop-data/` (self-hosted Mac) |
| `tests/` | Unit tests and fixtures |
| `docs/` | Extra documentation |

**Local data (not in git):**

- Data directory: `~/whoop-data/`
- Config directory: `~/.config/whoop/`
- Timezone for summaries: `Europe/Moscow`

Credentials are read from the **first file that exists** (search order):

1. `WHOOP_ENV_FILE` — explicit path
2. `<repo>/.whoop/env` — repo-local; gitignored; use when the Cursor agent cannot see `~/.config/whoop/`
3. `~/.config/whoop/env`, then `~/.config/whoop/.env`

**Home config (normal Terminal):**

```bash
mkdir -p ~/.config/whoop
chmod 700 ~/.config/whoop
cat > ~/.config/whoop/env <<'EOF'
WHOOP_CLIENT_ID=your_client_id
WHOOP_CLIENT_SECRET=your_client_secret
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
EOF
chmod 600 ~/.config/whoop/env
```

**Agent / repo-local copy** (never commit; `.whoop/` is in `.gitignore`):

```bash
mkdir -p /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/.whoop
cp ~/.config/whoop/env /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/.whoop/env
chmod 600 /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/.whoop/env
```

Use plain `KEY=value` lines in `env` files — not `export KEY=value`, no UTF-8 BOM, both keys non-empty.

Use plain `KEY=value` lines — not `export KEY=value`, no UTF-8 BOM, and both `WHOOP_CLIENT_ID` and `WHOOP_CLIENT_SECRET` must be non-empty.

Shell variables `WHOOP_CLIENT_ID` / `WHOOP_CLIENT_SECRET` override the file. `.env.example` in the repo is a reminder only (not read automatically).

**Troubleshoot “credentials are not configured”** (prints no secret values):

```bash
python -m scripts.whoop_client --check-env
```

Shows `home=`, `env_file_used`, and every candidate path with `exists=true/false`.

### One-time OAuth

From the repo root (venv activated):

```bash
python scripts/whoop_oauth.py
```

This starts a local callback on `http://127.0.0.1:8765/callback`, opens the WHOOP authorize page, exchanges the code, and writes `~/.config/whoop/tokens.json` (`chmod 600`). Re-run only if you revoke access or delete tokens.

After that, scheduled sync uses **refresh token** only (`whoop_client.refresh_access_token`); you do not need the browser again until tokens are invalid.

### Verify API access

```bash
python -m scripts.whoop_client --probe
```

Calls `GET /developer/v2/cycle?limit=1` (scope `read:cycles`) and prints a one-line summary.

### Telegram bot (optional)

1. In [@BotFather](https://t.me/BotFather), `/newbot` → copy the **bot token** (`TELEGRAM_BOT_TOKEN`).
2. Decide **where** summaries should arrive:
   - **Личный чат с ботом:** откройте бота → **Start** (`/start`). В `getUpdates` будет `message.chat.id` — положительное число (user id).
   - **Канал или супергруппа:** добавьте бота **администратором** (для канала — с правом публиковать). Напишите любое сообщение в канал/группу или перешлите пост боту. В `getUpdates` смотрите `channel_post.chat.id` или `message.chat.id` — обычно **`-100…`** (13+ цифр с минусом).
3. Скрипты передают `chat_id` в API **как число**, не как `@username`. Строка вида `@mychannel` **не поддерживается** — нужен numeric id из `getUpdates`.
4. Узнать id без сторонних ботов (подставьте свой токен локально, токен в лог не копируйте):

```bash
# токен из env-файла, не печатая его:
set -a && source <(grep -E '^TELEGRAM_' .whoop/env) && set +a
curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getMe" | python3 -m json.tool
curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getUpdates" | python3 -m json.tool
# ищите "chat": { "id": … } в message или channel_post
```

Если `getUpdates` пустой — сначала `/start` (личный чат) или сообщение в канале с ботом-админом, затем снова `getUpdates`.

**Ошибка `Bad Request: chat not found`:** токен обычно верный (иначе чаще `401`), а `TELEGRAM_CHAT_ID` не совпадает с чатом, куда бот реально может писать (чужой user id, id группы без бота, личный id вместо `-100…` канала). Сверьте id из шага 4 с значением в env.

Add to `~/.config/whoop/env` or `.whoop/env` (never commit):

```bash
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

Dry-run (prints HTML to stdout, no HTTP to Telegram):

```bash
python scripts/telegram_send.py "hello <b>WHOOP</b>" --dry-run
```

### Daily summary

Writes `~/whoop-data/daily/YYYY-MM-DD.md`, `~/whoop-data/latest.json`, and `~/whoop-data/rolling-7d.md`.  
Calendar day is **Europe/Moscow**. Without `--date`, the anchor day is **yesterday MSK** (typical noon digest for the prior day). On **Sunday** (or with `--week`), also sends a Mon–Sun table to Telegram.

```bash
python scripts/whoop_daily.py --dry-run
python scripts/whoop_daily.py --no-telegram
python scripts/whoop_daily.py --date 2026-12-05 --week
```

**Metrics in summaries** (from [WHOOP API v2](https://developer.whoop.com/api/) `score` when `score_state` is `SCORED`; omitted if pending/unscorable):

| Area | Fields used |
|------|-------------|
| Recovery | `recovery_score`, `hrv_rmssd_milli`, `resting_heart_rate`, optional `spo2_percentage` / `skin_temp_celsius` (4.0) |
| Sleep | `sleep_performance_percentage`, `stage_summary` (asleep / deep SWS / REM), `respiratory_rate`, `sleep_efficiency_percentage` |
| Day | Physiological **cycle** in the MSK window: `strain`, `kilojoule` → kcal (÷ 4.184), `average_heart_rate`, `max_heart_rate` — not always equal to calendar midnight–midnight |
| Workouts | `sport_name`, start–end duration, `strain`, HR, `kilojoule` → kcal |

**Not in API:** heart rate *during sleep* as a separate sleep field — WHOOP publishes **RHR on recovery** tied to that sleep/cycle. Distance/elevation on workouts appear only when WHOOP records them (often `null`).

## WHOOP OAuth app

| Setting | Value |
|---------|--------|
| Privacy Policy URL | `https://freeemn.github.io/Nur_Whoop/privacy.html` |
| Redirect URI | `http://127.0.0.1:8765/callback` |

In the [WHOOP Developer Dashboard](https://developer.whoop.com/), add a **Redirect URL** that matches **exactly** (character for character):

`http://127.0.0.1:8765/callback`

Common OAuth error `redirect_uri does not match pre-registered URLs` means the dashboard entry differs from what the script sends. **`127.0.0.1` is not the same as `localhost`** — if the dashboard has `http://localhost:8765/callback`, either change it to `127.0.0.1` or set in `.whoop/env`:

`WHOOP_REDIRECT_URI=http://localhost:8765/callback`

and use that same string in the dashboard. On startup, `whoop_oauth.py` prints the `redirect_uri` in use so you can copy it into WHOOP.

## Scopes

`offline`, `read:recovery`, `read:sleep`, `read:cycles`, `read:workout`

## Scheduling (macOS launchd)

Template: `launchd/com.freeemn.nur-whoop-daily.plist` — runs **12:00 (noon) every day** local Mac time.

`StartCalendarInterval` uses the **Mac system clock timezone**, not an IANA name in the plist.

- **Recommended:** System Settings → General → Date & Time → Time zone **Europe/Moscow** (or equivalent UTC+3). Then `Hour` 12 / `Minute` 0 = **12:00 noon** on that clock.
- **If the Mac stays on another zone:** change `Hour` / `Minute` in the plist so the wall-clock trigger matches when you want noon local (plist values always follow the Mac’s system timezone).

Before loading, edit **absolute paths** in the plist if your repo or home directory differs:

- `WorkingDirectory`
- `.venv/bin/python` in `ProgramArguments`
- `StandardOutPath` / `StandardErrorPath` → `~/whoop-data/sync.log`

Ensure `~/whoop-data` exists and OAuth/tokens are set up (one-time `whoop_oauth.py`).

**Install**

`ProgramArguments` must use **absolute** paths to both `python` and `whoop_daily.py` (see template plist).

```bash
mkdir -p ~/whoop-data
PLIST=/Users/husnullinilnur2/PycharmProjects/Nur_Whoop/launchd/com.freeemn.nur-whoop-daily.plist
# If reinstalling: bootstrap fails with "Input/output error" when the job is already loaded
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
```

**Unload**

```bash
PLIST=/Users/husnullinilnur2/PycharmProjects/Nur_Whoop/launchd/com.freeemn.nur-whoop-daily.plist
launchctl bootout "gui/$(id -u)" "$PLIST"
# or by label:
launchctl bootout "gui/$(id -u)" com.freeemn.nur-whoop-daily
```

**Test without waiting for the scheduled run**

```bash
/Users/husnullinilnur2/PycharmProjects/Nur_Whoop/.venv/bin/python \
  /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/scripts/whoop_daily.py --dry-run
# or run for real and tail the log:
/Users/husnullinilnur2/PycharmProjects/Nur_Whoop/.venv/bin/python \
  /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/scripts/whoop_daily.py
tail -50 ~/whoop-data/sync.log
```

No cloud cron in this repo.

### Cursor skill (optional)

Copy `docs/cursor-skill-whoop-daily/SKILL.md` → `~/.cursor/skills/whoop-daily/SKILL.md` so agents read `~/whoop-data/` and do not call the WHOOP API from chat.

## Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```