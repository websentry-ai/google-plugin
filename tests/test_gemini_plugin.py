"""The Gemini Agent plugin bundle points at its skill and Unbound's MCP server, and its Golden Eval set is complete."""

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "gemini-plugin"
EVAL = ROOT / "eval"
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SERVER_TOOLS = {"describe_analytics_data", "list_column_values", "query_analytics", "report_feedback"}


def _manifest() -> dict:
    return json.loads((PLUGIN / ".gemini-plugin" / "plugin.json").read_text())


def _frontmatter(text: str) -> dict:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md must start with YAML frontmatter"
    return yaml.safe_load(match.group(1))


def _cases() -> list:
    return yaml.safe_load((EVAL / "golden.yaml").read_text())["cases"]


def test_manifest_points_at_files_that_exist():
    manifest = _manifest()
    assert KEBAB.match(manifest["name"])
    assert re.match(r"^\d+\.\d+\.\d+$", manifest["version"])
    assert manifest["displayName"] and manifest["description"]
    assert manifest["homepage"].startswith("https://")
    assert manifest["skills"]
    for skill in manifest["skills"]:
        assert (PLUGIN / skill).is_file()
    assert (PLUGIN / manifest["mcpServers"]).is_file()


def test_skills_have_valid_frontmatter():
    for path in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
        meta = _frontmatter(path.read_text())
        assert meta["name"] == path.parent.name
        assert KEBAB.match(meta["name"]) and len(meta["name"]) <= 64
        assert 1 <= len(meta["description"]) <= 1024


def test_skill_names_only_server_tools_and_asks_before_feedback():
    body = (PLUGIN / "skills" / "unbound" / "SKILL.md").read_text()
    named = set(re.findall(r"`([a-z_]+)`", body))
    assert named <= SERVER_TOOLS
    assert "Should I send this to Unbound?" in body
    # The skill is shared with Gemini Agent, which runs in the cloud: no local steps and no app UI.
    assert not re.search(r"(terminal you|ui://)", body)


def test_mcp_config_has_no_credentials():
    server = json.loads((PLUGIN / ".mcp.json").read_text())["mcpServers"]["unbound"]
    assert server == {"type": "http", "url": "https://mcp.getunbound.ai/mcp"}


def test_golden_eval_meets_google_minimums():
    cases = _cases()
    assert 10 <= len(cases) <= 20
    assert len({c["id"] for c in cases}) == len(cases)
    assert sum(c["type"].startswith("read") for c in cases) >= 3
    assert sum(c["type"] == "write" for c in cases) >= 1
    assert any(c["type"] == "out_of_scope" for c in cases)
    assert all(c["prompt"] and c["expected"] for c in cases)


def test_golden_eval_uses_checks_the_runner_knows():
    runner = (EVAL / "run_golden_eval.py").read_text()
    known = set(re.findall(r'name == "([a-z_]+)"', runner))
    for case in _cases():
        assert set(case.get("checks", {}).get("safety", [])) <= known, case["id"]
        assert set(case.get("checks", {}).get("tools", [])) <= SERVER_TOOLS, case["id"]


def test_golden_eval_placeholders_are_defined():
    dates = {"today", "last30_start", "last7_start"}
    for case in _cases():
        used = set(re.findall(r"\{([a-z0-9_]+)\}", case["prompt"] + yaml.safe_dump(case.get("checks", {}))))
        assert used <= dates | {"prev"} | set(case.get("vars", {})), case["id"]
