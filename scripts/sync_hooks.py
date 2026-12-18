#!/usr/bin/env python3
"""Copy Unbound's Antigravity hook and login code from websentry-ai/setup into the plugin, pinned to one commit, with
their runtime downloads removed (strip_downloads.py), and raise the plugin's patch version. The sync never fails because
setup changed: anything the strip couldn't do is written to SYNC_NOTES.md for the sync PR's body.

  python3 scripts/sync_hooks.py           # pin the newest commit on setup's main, if the shipped code changes
  python3 scripts/sync_hooks.py <sha>     # pin that commit
  python3 scripts/sync_hooks.py --check   # fail unless the vendored files are the pinned commit's, stripped
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from strip_downloads import strip  # noqa: E402

REPO = "websentry-ai/setup"
FILES = {"unbound.py": "antigravity/hooks/unbound.py", "setup.py": "antigravity/hooks/setup.py"}
ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "antigravity-plugin"
VENDOR = PLUGIN / "vendor"
UPSTREAM = VENDOR / "UPSTREAM.json"
# The sync workflow puts this in the PR body; .gitignore keeps it out of commits.
NOTES = ROOT / "SYNC_NOTES.md"
LOGIN = PLUGIN / "skills" / "unbound-login" / "login.py"
MANIFEST = PLUGIN / ".antigravity-plugin" / "plugin.json"
VERSION = re.compile(r'("version":\s*")(\d+)\.(\d+)\.(\d+)(")')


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


def _stripped(fetched: dict) -> tuple:
    """The stripped files, and the notes on anything the strip couldn't do."""
    login = LOGIN.read_text(encoding="utf-8")
    files, notes = {}, []
    for name, data in fetched.items():
        files[name], file_notes = strip(name, data, login)
        notes += file_notes
    return files, notes


def bump_patch() -> str:
    """Raises the plugin's patch version by one (0.1.0 to 0.1.1), so each synced hook ships as a new version."""
    text = MANIFEST.read_text(encoding="utf-8")
    match = VERSION.search(text)
    version = f"{match[2]}.{match[3]}.{int(match[4]) + 1}"
    MANIFEST.write_text(text[:match.start()] + match[1] + version + match[5] + text[match.end():], encoding="utf-8")
    return version


def check() -> int:
    pin = json.loads(UPSTREAM.read_text())
    fetched = _fetch(pin["commit"])
    vendored, _ = _stripped(fetched)
    bad = [name for name, data in fetched.items()
           if _sha256(data) != pin["sha256"][name] or (VENDOR / name).read_bytes() != vendored[name]]
    if bad:
        print(f"Vendored files differ from {REPO}@{pin['commit']} with downloads stripped: {', '.join(bad)}")
        return 1
    print(f"Vendored files match {REPO}@{pin['commit']}")
    return 0


def sync(sha: str) -> int:
    fetched = _fetch(sha)
    vendored, notes = _stripped(fetched)
    changed = any(not (VENDOR / n).exists() or (VENDOR / n).read_bytes() != d for n, d in vendored.items())
    if not changed:
        # Keep the old pin, so the sync job opens no PR when setup's change didn't touch the shipped code.
        print(f"Already up to date with {REPO}@{sha}")
        return 0
    for name, data in vendored.items():
        (VENDOR / name).write_bytes(data)
    UPSTREAM.write_text(json.dumps({
        "repo": REPO,
        "commit": sha,
        "files": FILES,
        "sha256": {name: _sha256(data) for name, data in fetched.items()},
        "vendored_sha256": {name: _sha256(data) for name, data in vendored.items()},
    }, indent=2) + "\n")
    NOTES.write_text("".join(f"- {note}\n" for note in notes) or "- The strip found everything it removes.\n")
    print(f"Synced {REPO}@{sha} as version {bump_patch()}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--check"]:
        sys.exit(check())
    sys.exit(sync(args[0] if args else _main_sha()))
