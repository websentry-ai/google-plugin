#!/usr/bin/env python3
"""Copy Unbound's Antigravity hook and login code from websentry-ai/setup into the plugin, pinned to one commit.

  python3 scripts/sync_hooks.py           # pin the newest commit on setup's main, bump the plugin version on change
  python3 scripts/sync_hooks.py <sha>     # pin that commit
  python3 scripts/sync_hooks.py --check   # fail unless the vendored files match the pinned commit byte for byte
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = "websentry-ai/setup"
FILES = {"unbound.py": "antigravity/hooks/unbound.py", "setup.py": "antigravity/hooks/setup.py"}
PLUGIN = Path(__file__).resolve().parent.parent / "antigravity-plugin"
VENDOR = PLUGIN / "vendor"
UPSTREAM = VENDOR / "UPSTREAM.json"
MANIFEST = PLUGIN / ".antigravity-plugin" / "plugin.json"


def _curl(url: str) -> bytes:
    return subprocess.run(["curl", "-fsSL", "--retry", "3", url], check=True, capture_output=True).stdout


def _main_sha() -> str:
    sha = json.loads(_curl(f"https://api.github.com/repos/{REPO}/commits/main"))["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise SystemExit(f"Unexpected commit id from GitHub: {sha!r}")
    return sha


def _fetch(sha: str) -> dict:
    return {name: _curl(f"https://raw.githubusercontent.com/{REPO}/{sha}/{path}") for name, path in FILES.items()}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check() -> int:
    pin = json.loads(UPSTREAM.read_text())
    fetched = _fetch(pin["commit"])
    bad = [name for name, data in fetched.items()
           if _sha256(data) != pin["sha256"][name] or (VENDOR / name).read_bytes() != data]
    if bad:
        print(f"Vendored files differ from {REPO}@{pin['commit']}: {', '.join(bad)}")
        return 1
    print(f"Vendored files match {REPO}@{pin['commit']}")
    return 0


def sync(sha: str) -> int:
    fetched = _fetch(sha)
    changed = any(not (VENDOR / n).exists() or (VENDOR / n).read_bytes() != d for n, d in fetched.items())
    VENDOR.mkdir(exist_ok=True)
    for name, data in fetched.items():
        (VENDOR / name).write_bytes(data)
    UPSTREAM.write_text(json.dumps({
        "repo": REPO,
        "commit": sha,
        "files": FILES,
        "sha256": {name: _sha256(data) for name, data in fetched.items()},
    }, indent=2) + "\n")
    if changed:
        # Edit only the version line, so the rest of plugin.json keeps its formatting.
        text = MANIFEST.read_text()
        major, minor, patch = (int(p) for p in json.loads(text)["version"].split("."))
        version = f"{major}.{minor}.{patch + 1}"
        MANIFEST.write_text(re.sub(r'("version":\s*")[^"]*(")', rf"\g<1>{version}\g<2>", text, count=1))
        print(f"Synced {REPO}@{sha}; plugin version is now {version}")
    else:
        print(f"Already up to date with {REPO}@{sha}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--check"]:
        sys.exit(check())
    sys.exit(sync(args[0] if args else _main_sha()))
