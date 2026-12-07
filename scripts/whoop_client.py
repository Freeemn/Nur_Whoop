"""Minimal WHOOP API client: env, tokens, refresh, and authenticated GET."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import requests

API_BASE = "https://api.prod.whoop.com"
AUTH_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"
MSK = ZoneInfo("Europe/Moscow")

_SLEEP_PATH = "/developer/v2/activity/sleep"
_RECOVERY_PATH = "/developer/v2/recovery"
_CYCLE_PATH = "/developer/v2/cycle"
_WORKOUT_PATH = "/developer/v2/activity/workout"

CONFIG_DIR = Path.home() / ".config" / "whoop"
ENV_FILE: Path = CONFIG_DIR / "env"
ENV_FILE_ALT: Path = CONFIG_DIR / ".env"
TOKENS_FILE = CONFIG_DIR / "tokens.json"
REQUIRED_ENV_KEYS = ("WHOOP_CLIENT_ID", "WHOOP_CLIENT_SECRET")
OPTIONAL_ENV_KEYS = ("WHOOP_REDIRECT_URI",)

def _setup_instructions() -> str:
    repo_env = _REPO_ROOT / ".whoop" / "env"
    return f"""WHOOP credentials are not configured.

Option A — repo-local (works when the agent shell cannot see ~/.config/whoop/):
   mkdir -p {repo_env.parent}
   cp ~/.config/whoop/env {repo_env}
   chmod 600 {repo_env}

Option B — home config:
   mkdir -p {CONFIG_DIR} && chmod 700 {CONFIG_DIR}
   # put WHOOP_CLIENT_ID and WHOOP_CLIENT_SECRET in {ENV_FILE} (chmod 600)

Or set WHOOP_ENV_FILE to a custom path, or export WHOOP_CLIENT_ID / WHOOP_CLIENT_SECRET.

Then:
   python scripts/whoop_oauth.py
   python -m scripts.whoop_client --probe
"""


SETUP_INSTRUCTIONS = _setup_instructions()


def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass


def _strip_surrounding_quotes(value: str) -> str:
    """Remove optional matching single or double quotes around an env value."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _normalize_env_key(key: str) -> str:
    key = key.strip().lstrip("\ufeff")
    if key.startswith("export "):
        key = key[7:].strip()
    return key


def env_file_candidates() -> list[tuple[str, Path]]:
    """Ordered search paths (first existing file wins in resolve_env_file)."""
    candidates: list[tuple[str, Path]] = []
    custom = os.environ.get("WHOOP_ENV_FILE", "").strip()
    if custom:
        candidates.append(("WHOOP_ENV_FILE", Path(custom).expanduser()))
    candidates.append(("repo_root/.whoop/env", _REPO_ROOT / ".whoop" / "env"))
    cwd = Path.cwd().resolve()
    if cwd != _REPO_ROOT.resolve():
        candidates.append(("cwd/.whoop/env", cwd / ".whoop" / "env"))
    candidates.append(("~/.config/whoop/env", ENV_FILE))
    candidates.append(("~/.config/whoop/.env", ENV_FILE_ALT))
    return candidates


def resolve_env_file() -> Path | None:
    for _, path in env_file_candidates():
        if path.is_file():
            return path.resolve()
    return None


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    # utf-8-sig strips a UTF-8 BOM if present
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = _normalize_env_key(key)
        value = _strip_surrounding_quotes(value)
        if key:
            out[key] = value
    return out


def load_env() -> dict[str, str]:
    """Load KEY=VALUE from WHOOP_ENV_FILE, repo .whoop/env, or ~/.config/whoop/."""
    path = resolve_env_file()
    merged = _parse_env_file(path) if path else {}
    for key in REQUIRED_ENV_KEYS + OPTIONAL_ENV_KEYS:
        if key in os.environ and os.environ[key].strip():
            merged[key] = os.environ[key].strip()
    return merged


def credential_check() -> dict[str, Any]:
    """Diagnostic without secret values (for troubleshooting)."""
    path = resolve_env_file()
    from_file = _parse_env_file(path) if path else {}
    merged = load_env()
    keys_in_file = sorted(from_file.keys())
    missing: list[str] = []
    empty: list[str] = []
    for key in REQUIRED_ENV_KEYS:
        if key not in from_file and key not in os.environ:
            missing.append(key)
        elif not merged.get(key, "").strip():
            empty.append(key)
    candidates = [
        {
            "label": label,
            "path": str(p.resolve()) if p.is_absolute() else str(p),
            "exists": p.is_file(),
        }
        for label, p in env_file_candidates()
    ]
    return {
        "home": str(Path.home()),
        "repo_root": str(_REPO_ROOT),
        "cwd": str(Path.cwd().resolve()),
        "config_dir": str(CONFIG_DIR),
        "candidates": candidates,
        "env_file_used": str(path) if path else None,
        "keys_in_file": keys_in_file,
        "missing_keys": missing,
        "empty_keys": empty,
        "credentials_ok": all(
            merged.get(k, "").strip() for k in REQUIRED_ENV_KEYS
        ),
        "shell_overrides": [
            k for k in REQUIRED_ENV_KEYS if os.environ.get(k, "").strip()
        ],
    }


def print_credential_check() -> None:
    c = credential_check()
    print(f"home={c['home']}")
    print(f"repo_root={c['repo_root']}")
    print(f"cwd={c['cwd']}")
    print("candidates (in search order):")
    for item in c["candidates"]:
        print(f"  - {item['label']}: {item['path']} exists={item['exists']}")
    print(f"env_file_used: {c['env_file_used']}")
    print(f"keys_in_file: {', '.join(c['keys_in_file']) or '(none)'}")
    print(f"missing_keys: {', '.join(c['missing_keys']) or '(none)'}")
    print(f"empty_keys: {', '.join(c['empty_keys']) or '(none)'}")
    print(f"shell_overrides: {', '.join(c['shell_overrides']) or '(none)'}")
    print(f"credentials_ok: {c['credentials_ok']}")


def require_oauth_credentials() -> tuple[str, str]:
    env = load_env()
    client_id = env.get("WHOOP_CLIENT_ID", "").strip()
    client_secret = env.get("WHOOP_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        print(SETUP_INSTRUCTIONS, file=sys.stderr)
        print(
            "\nDiagnose (no secrets printed): "
            "python -m scripts.whoop_client --check-env",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return client_id, client_secret


def load_tokens() -> dict[str, Any] | None:
    if not TOKENS_FILE.is_file():
        return None
    try:
        data = json.loads(TOKENS_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict) or not data.get("access_token"):
        return None
    return data


def save_tokens(data: dict[str, Any]) -> None:
    ensure_config_dir()
    TOKENS_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(TOKENS_FILE, 0o600)
    except OSError:
        pass


def refresh_access_token() -> dict[str, Any]:
    """Exchange refresh_token for a new access token; persist and return token bundle."""
    client_id, client_secret = require_oauth_credentials()
    tokens = load_tokens()
    if not tokens or not tokens.get("refresh_token"):
        print(
            "No refresh token at "
            f"{TOKENS_FILE}. Run: python scripts/whoop_oauth.py",
            file=sys.stderr,
        )
        raise SystemExit(1)

    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client_id,
            "client_secret": client_secret,
        },
        headers={"Accept": "application/json"},
        timeout=60,
    )
    if not response.ok:
        print(
            f"Token refresh failed ({response.status_code}): {response.text}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    body = response.json()
    expires_in = int(body.get("expires_in", 3600))
    updated = {
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token", tokens["refresh_token"]),
        "expires_at": time.time() + expires_in,
    }
    if body.get("token_type"):
        updated["token_type"] = body["token_type"]
    save_tokens(updated)
    return updated


def _access_token_for_request() -> str:
    tokens = load_tokens()
    if not tokens:
        print(
            f"No tokens at {TOKENS_FILE}. Run: python scripts/whoop_oauth.py",
            file=sys.stderr,
        )
        raise SystemExit(1)
    expires_at = float(tokens.get("expires_at", 0))
    if expires_at and time.time() >= expires_at - 60:
        tokens = refresh_access_token()
    return str(tokens["access_token"])


def api_get(path: str, *, params: dict[str, Any] | None = None) -> Any:
    """GET JSON from WHOOP API; refresh once on 401 and retry."""
    if not path.startswith("/"):
        path = "/" + path
    url = f"{API_BASE}{path}"

    def _do_get(access_token: str) -> requests.Response:
        return requests.get(
            url,
            params=params,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
            timeout=60,
        )

    access_token = _access_token_for_request()
    response = _do_get(access_token)
    if response.status_code == 401:
        tokens = refresh_access_token()
        response = _do_get(str(tokens["access_token"]))
    if not response.ok:
        raise requests.HTTPError(
            f"GET {path} failed: {response.status_code} {response.text}",
            response=response,
        )
    return response.json()


def _utc_iso_z(instant: datetime) -> str:
    utc = instant.astimezone(timezone.utc)
    text = utc.strftime("%Y-%m-%dT%H:%M:%S.%f")
    return text[:-3] + "Z"


def msk_calendar_window(start_day: date, end_day_exclusive: date) -> tuple[str, str]:
    """Inclusive MSK calendar [start_day, end_day_exclusive) → WHOOP start/end UTC params."""
    start_local = datetime.combine(start_day, dt_time.min, tzinfo=MSK)
    end_local = datetime.combine(end_day_exclusive, dt_time.min, tzinfo=MSK)
    return _utc_iso_z(start_local), _utc_iso_z(end_local)


def fetch_collection(
    path: str,
    *,
    start: str,
    end: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Paginate a WHOOP v2 collection until next_token is absent."""
    records: list[dict[str, Any]] = []
    params: dict[str, Any] = {"start": start, "end": end, "limit": limit}
    while True:
        page = api_get(path, params=params)
        if isinstance(page.get("records"), list):
            records.extend(page["records"])
        token = page.get("next_token")
        if not token:
            break
        params = {"nextToken": token}
    return records


def fetch_day(day: date) -> dict[str, Any]:
    """MSK calendar day → sleep, recovery, cycles, workouts (UTC query window)."""
    start, end = msk_calendar_window(day, day + timedelta(days=1))
    return {
        "date": day.isoformat(),
        "timezone": "Europe/Moscow",
        "window_utc": {"start": start, "end": end},
        "sleep": fetch_collection(_SLEEP_PATH, start=start, end=end),
        "recovery": fetch_collection(_RECOVERY_PATH, start=start, end=end),
        "cycles": fetch_collection(_CYCLE_PATH, start=start, end=end),
        "workouts": fetch_collection(_WORKOUT_PATH, start=start, end=end),
    }


def fetch_week(start_monday: date) -> dict[str, Any]:
    """MSK week Mon–Sun (7 days) starting start_monday; paginated per resource type."""
    if start_monday.weekday() != 0:
        raise ValueError("start_monday must be a Monday (weekday() == 0)")
    week_end_exclusive = start_monday + timedelta(days=7)
    start, end = msk_calendar_window(start_monday, week_end_exclusive)
    return {
        "start": start_monday.isoformat(),
        "end": (week_end_exclusive - timedelta(days=1)).isoformat(),
        "timezone": "Europe/Moscow",
        "window_utc": {"start": start, "end": end},
        "sleep": fetch_collection(_SLEEP_PATH, start=start, end=end),
        "recovery": fetch_collection(_RECOVERY_PATH, start=start, end=end),
        "cycles": fetch_collection(_CYCLE_PATH, start=start, end=end),
        "workouts": fetch_collection(_WORKOUT_PATH, start=start, end=end),
    }


def probe() -> dict[str, Any]:
    """Safe v2 check: latest cycle (limit=1), scope read:cycles."""
    return api_get(_CYCLE_PATH, params={"limit": 1})


def probe_summary(data: dict[str, Any]) -> str:
    n = len(data.get("records") or [])
    return f"probe OK: cycle collection returned {n} record(s)"


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    if args == ["--check-env"]:
        print_credential_check()
        return
    if args != ["--probe"]:
        print(
            "Usage: python -m scripts.whoop_client --probe | --check-env",
            file=sys.stderr,
        )
        raise SystemExit(2)
    require_oauth_credentials()
    data = probe()
    print(probe_summary(data))


if __name__ == "__main__":
    main()