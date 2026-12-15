"""Each plugin's copies of the shared files match the source in shared/ (run scripts/sync_shared.py after an edit)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_plugin_copies_match_shared():
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_shared.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout
