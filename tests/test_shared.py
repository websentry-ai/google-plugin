"""Each plugin folder is installed on its own, so each carries a copy of the root LICENSE that must match it."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("plugin", ["antigravity-plugin", "gemini-plugin"])
def test_plugin_license_matches_the_root_license(plugin):
    assert (ROOT / plugin / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
