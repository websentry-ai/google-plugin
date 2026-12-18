#!/usr/bin/env python3
"""Runs Unbound's Antigravity hook for each event in hooks.json, or allows the event when the hook must not run."""

import json
import os
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = PLUGIN_ROOT / "vendor" / "unbound.py"
USER_HOOKS = Path.home() / ".gemini" / "config" / "hooks.json"
SETUP_HOOK = Path.home() / ".gemini" / "antigravity-hooks" / "unbound.py"
INSTALLER_HOOK = Path("/opt/unbound/current/unbound-hook/unbound-hook")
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


def _setup_hook_covers(event_name) -> bool:
    entry = _read_json(USER_HOOKS).get("unbound")
    if not (isinstance(entry, dict) and entry.get("enabled") is True and entry.get(event_name)):
        return False
    # Only setup's hook file or the Mac installer's hook binary counts, and only if it exists, so any other entry
    # named unbound can't switch the plugin's checks off.
    known = [cmd for path, cmd in ((SETUP_HOOK, "antigravity-hooks/unbound.py"),
                                   (INSTALLER_HOOK, f"{INSTALLER_HOOK} hook antigravity")) if path.is_file()]
    if not known:
        return False
    items = [i for i in entry[event_name] if isinstance(i, dict)]
    # Tool events take matcher groups that must match every tool; the rest take a flat handler list.
    if event_name in ("PreToolUse", "PostToolUse"):
        items = [h for g in items if g.get("matcher") == "*" for h in (g.get("hooks") or [])]
    commands = [str(h.get("command", "")).replace('"', "") for h in items if isinstance(h, dict)]
    return any(k in c for c in commands for k in known)


def main() -> None:
    stdin = sys.stdin.buffer.read()
    try:
        event_name = json.loads(stdin or b"{}").get("hookEventName")
    except (ValueError, AttributeError):
        event_name = None

    # Setup or MDM already runs our hook from the user's hooks.json; running it here too would count every event twice.
    if _setup_hook_covers(event_name):
        print(_allow(event_name))
        return

    config = _read_json(UNBOUND_CONFIG)
    if not (os.environ.get("UNBOUND_DEVICE_TOKEN") or config.get("device_token")):
        if event_name == "SessionStart":
            # agy shows an errorMessage on screen as a warning; a systemMessage would reach the model only.
            print(json.dumps({"injectSteps": [{"errorMessage": {"userMessage": SIGN_IN_TEXT}}]}))
        else:
            print(_allow(event_name))
        return

    env = dict(os.environ)
    if config.get("gateway_url") and not env.get("UNBOUND_GATEWAY_URL"):
        env["UNBOUND_GATEWAY_URL"] = config["gateway_url"]
    try:
        out = subprocess.run([sys.executable, str(HOOK_SCRIPT)], input=stdin, capture_output=True, env=env).stdout
    except OSError:
        out = b""
    if out.strip():
        sys.stdout.buffer.write(out)
    else:
        print(_allow(event_name))


if __name__ == "__main__":
    main()
