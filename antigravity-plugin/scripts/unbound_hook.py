#!/usr/bin/env python3
"""Runs Unbound's Antigravity hook for each event in hooks.json, or allows the event when the hook must not run."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = PLUGIN_ROOT / "vendor" / "unbound.py"
USER_HOOKS = Path.home() / ".gemini" / "config" / "hooks.json"
UNBOUND_CONFIG = Path.home() / ".unbound" / "config.json"
SIGN_IN_TEXT = "Unbound is not signed in on this machine, so its checks are off. Run /unbound-login to sign in."


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _allow(event_name) -> str:
    # Antigravity blocks a tool on {}, so PreToolUse needs an explicit allow.
    return json.dumps({"decision": "allow"} if event_name == "PreToolUse" else {})


def _hook_command() -> list:
    binary = shutil.which("unbound-hook")
    return [binary, "hook", "antigravity"] if binary else [sys.executable, str(HOOK_SCRIPT)]


def _setup_hook_active() -> bool:
    entry = _read_json(USER_HOOKS).get("unbound")
    return isinstance(entry, dict) and entry.get("enabled") is True and bool(entry.get("PreToolUse"))


def main() -> None:
    stdin = sys.stdin.buffer.read()
    try:
        event_name = json.loads(stdin or b"{}").get("hookEventName")
    except (ValueError, AttributeError):
        event_name = None

    # Setup or MDM already runs our hook from the user's hooks.json; running it here too would count every event twice.
    if _setup_hook_active():
        print(_allow(event_name))
        return

    config = _read_json(UNBOUND_CONFIG)
    if not (os.environ.get("UNBOUND_DEVICE_TOKEN") or config.get("device_token")):
        if event_name == "SessionStart":
            print(json.dumps({"injectSteps": [{"systemMessage": {
                "systemMessage": SIGN_IN_TEXT, "metadata": {"user_markdown": SIGN_IN_TEXT}}}]}))
        else:
            print(_allow(event_name))
        return

    env = dict(os.environ)
    if config.get("gateway_url") and not env.get("UNBOUND_GATEWAY_URL"):
        env["UNBOUND_GATEWAY_URL"] = config["gateway_url"]
    try:
        out = subprocess.run(_hook_command(), input=stdin, capture_output=True, env=env).stdout
    except OSError:
        out = b""
    if out.strip():
        sys.stdout.buffer.write(out)
    else:
        print(_allow(event_name))


if __name__ == "__main__":
    main()
