"""Copy the files both plugins share into each plugin folder; --check fails if a copy is out of date."""

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ["antigravity-plugin", "gemini-plugin"]
# Source in the repo -> path inside each plugin. Each plugin folder is installed on its own, so it needs its own copy.
SHARED = {
    "shared/skills/unbound/SKILL.md": "skills/unbound/SKILL.md",
    "LICENSE": "LICENSE",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    for plugin in PLUGINS:
        for source, target in SHARED.items():
            src, dst = ROOT / source, ROOT / plugin / target
            if dst.is_file() and dst.read_bytes() == src.read_bytes():
                continue
            if args.check:
                stale.append(f"{plugin}/{target}")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                print(f"updated {plugin}/{target}")
    if stale:
        print("Out of date, run python scripts/sync_shared.py: " + ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
