#!/usr/bin/env python3
"""One-time WHOOP OAuth authorization code flow; writes ~/.config/whoop/tokens.json."""

from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import time as _time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests

from scripts.whoop_client import (
    AUTH_URL,
    TOKEN_URL,
    TOKENS_FILE,
    ensure_config_dir,
    load_env,
    require_oauth_credentials,
    save_tokens,
)

DEFAULT_REDIRECT_URI = "http://127.0.0.1:8765/callback"
SCOPES = "offline read:recovery read:sleep read:cycles read:workout"
_ADDR_IN_USE = {48, 98}  # macOS / Linux EADDRINUSE


class _ReuseHTTPServer(HTTPServer):
    allow_reuse_address = True


def _process_command(pid: int) -> str:
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip()


def _process_uid(pid: int) -> int | None:
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "uid="],
        capture_output=True,
        text=True,
        check=False,
    )
    text = result.stdout.strip()
    if not text.isdigit():
        return None
    return int(text)


def _pids_listening_on_tcp_port(port: int) -> list[int]:
    try:
        result = subprocess.run(
            ["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return []
    if result.returncode != 0:
        return []
    pids: list[int] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def _is_stale_whoop_oauth_process(pid: int) -> bool:
    uid = _process_uid(pid)
    if uid is None or uid != os.getuid():
        return False
    cmd = _process_command(pid).lower()
    return "whoop_oauth" in cmd


def _clear_stale_whoop_oauth_listeners(port: int) -> list[int]:
    """SIGTERM stale whoop_oauth.py listeners on port; return pids signalled."""
    killed: list[int] = []
    for pid in _pids_listening_on_tcp_port(port):
        if not _is_stale_whoop_oauth_process(pid):
            continue
        os.kill(pid, signal.SIGTERM)
        killed.append(pid)
    if killed:
        _time.sleep(0.5)
    return killed


def _print_port_in_use_help(port: int) -> None:
    print(
        f"\nPort {port} is already in use. Inspect listeners:\n"
        f"  lsof -nP -iTCP:{port} -sTCP:LISTEN\n"
        "If a stuck WHOOP OAuth run is yours, stop it (example):\n"
        f"  kill $(lsof -t -iTCP:{port} -sTCP:LISTEN)",
        file=sys.stderr,
    )


def _create_oauth_server(
    listen_host: str,
    listen_port: int,
) -> _ReuseHTTPServer:
    try:
        return _ReuseHTTPServer((listen_host, listen_port), _OAuthCallbackHandler)
    except OSError as exc:
        if getattr(exc, "errno", None) not in _ADDR_IN_USE:
            raise
        cleared = _clear_stale_whoop_oauth_listeners(listen_port)
        if cleared:
            print(
                f"Stopped stale whoop_oauth listener(s): {', '.join(map(str, cleared))}",
                file=sys.stderr,
            )
            try:
                return _ReuseHTTPServer(
                    (listen_host, listen_port), _OAuthCallbackHandler
                )
            except OSError:
                pass
        _print_port_in_use_help(listen_port)
        raise SystemExit(1) from exc


def get_redirect_uri() -> str:
    """Single redirect_uri for auth URL and token exchange (must match WHOOP dashboard)."""
    custom = load_env().get("WHOOP_REDIRECT_URI", "").strip()
    return custom or DEFAULT_REDIRECT_URI


def _listen_target(redirect_uri: str) -> tuple[str, int, str]:
    parsed = urlparse(redirect_uri)
    if parsed.scheme != "http":
        print(
            "WHOOP_REDIRECT_URI must use http:// for local callback (not https).",
            file=sys.stderr,
        )
        raise SystemExit(1)
    host = parsed.hostname
    if not host:
        print("WHOOP_REDIRECT_URI must include a host.", file=sys.stderr)
        raise SystemExit(1)
    port = parsed.port if parsed.port is not None else 80
    path = parsed.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    return host, port, path


class _OAuthCallbackHandler(BaseHTTPRequestHandler):
    auth_code: str | None = None
    auth_error: str | None = None
    expected_state: str = ""
    callback_path: str = "/callback"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != _OAuthCallbackHandler.callback_path:
            self.send_response(404)
            self.end_headers()
            return

        params = parse_qs(parsed.query)
        if "error" in params:
            _OAuthCallbackHandler.auth_error = params["error"][0]
            if "error_description" in params:
                _OAuthCallbackHandler.auth_error += (
                    ": " + params["error_description"][0]
                )
        elif "code" in params:
            state = params.get("state", [""])[0]
            if state != _OAuthCallbackHandler.expected_state:
                _OAuthCallbackHandler.auth_error = "state mismatch"
            else:
                _OAuthCallbackHandler.auth_code = params["code"][0]
        else:
            _OAuthCallbackHandler.auth_error = "missing code in callback"

        body = b"<html><body><p>Authorization complete. You can close this window.</p></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

        threading.Thread(target=self.server.shutdown, daemon=True).start()


def _build_authorize_url(client_id: str, state: str, redirect_uri: str) -> str:
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": SCOPES,
            "state": state,
        }
    )
    return f"{AUTH_URL}?{query}"


def _exchange_code(
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
) -> dict[str, Any]:
    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret,
        },
        headers={"Accept": "application/json"},
        timeout=60,
    )
    if not response.ok:
        print(
            f"Token exchange failed ({response.status_code}): {response.text}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return response.json()


def run_oauth() -> None:
    client_id, client_secret = require_oauth_credentials()
    ensure_config_dir()

    redirect_uri = get_redirect_uri()
    listen_host, listen_port, callback_path = _listen_target(redirect_uri)
    _OAuthCallbackHandler.callback_path = callback_path

    state = secrets.token_urlsafe(32)
    _OAuthCallbackHandler.expected_state = state
    _OAuthCallbackHandler.auth_code = None
    _OAuthCallbackHandler.auth_error = None

    authorize_url = _build_authorize_url(client_id, state, redirect_uri)
    server = _create_oauth_server(listen_host, listen_port)

    print(f"redirect_uri (register in WHOOP Developer Dashboard): {redirect_uri}")
    print(f"Listening on http://{listen_host}:{listen_port}{callback_path}")
    print(
        "WHOOP must list the same redirect_uri byte-for-byte "
        "(127.0.0.1 is not localhost)."
    )
    print("Opening browser for WHOOP sign-in…")
    if not webbrowser.open(authorize_url):
        print("Could not open a browser. Open this URL manually:")
        print(authorize_url)

    server.handle_request()

    if _OAuthCallbackHandler.auth_error:
        print(f"OAuth error: {_OAuthCallbackHandler.auth_error}", file=sys.stderr)
        raise SystemExit(1)
    if not _OAuthCallbackHandler.auth_code:
        print("No authorization code received.", file=sys.stderr)
        raise SystemExit(1)

    body = _exchange_code(
        client_id,
        client_secret,
        _OAuthCallbackHandler.auth_code,
        redirect_uri,
    )
    expires_in = int(body.get("expires_in", 3600))
    token_bundle: dict[str, Any] = {
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token", ""),
        "expires_at": time.time() + expires_in,
    }
    if body.get("token_type"):
        token_bundle["token_type"] = body["token_type"]
    save_tokens(token_bundle)


def main() -> None:
    run_oauth()
    print(f"Tokens saved to {TOKENS_FILE}")


if __name__ == "__main__":
    main()