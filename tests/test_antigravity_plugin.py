"""The Antigravity plugin bundle follows Antigravity's plugin rules and names only Unbound's MCP tools."""

import json
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "antigravity-plugin"
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Top-level keys Antigravity's plugin.json schema allows; it rejects any other (additionalProperties: false).
MANIFEST_KEYS = {
    "$schema", "name", "displayName", "description", "version", "logo", "suggestedPrompts", "skills", "author",
    "homepage", "repository", "license", "keywords", "disabled", "extensions",
}
# The tools Unbound's MCP server registers.
SERVER_TOOLS = {"describe_analytics_data", "list_column_values", "query_analytics", "report_feedback"}


def _manifest() -> dict:
    return json.loads((PLUGIN / ".antigravity-plugin" / "plugin.json").read_text())


def _frontmatter(text: str) -> dict:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md must start with YAML frontmatter"
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


def test_manifest_meets_marketplace_rules():
    manifest = _manifest()
    assert set(manifest) <= MANIFEST_KEYS
    assert KEBAB.match(manifest["name"])
    assert re.match(r"^\d+\.\d+\.\d+$", manifest["version"])
    assert 120 <= len(manifest["description"]) <= 160
    assert len(manifest["suggestedPrompts"]) <= 3
    assert manifest["author"]["url"].startswith("https://")
    assert manifest["homepage"].startswith("https://")
    assert all(k == k.lower() for k in manifest["keywords"])
    logo = (PLUGIN / manifest["logo"]).read_text()
    width, height = (int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', logo).groups())
    assert width == height >= 128


def test_skills_have_valid_frontmatter():
    skills = sorted((PLUGIN / "skills").glob("*/SKILL.md"))
    assert skills
    for path in skills:
        meta = _frontmatter(path.read_text())
        assert meta["name"] == path.parent.name
        assert KEBAB.match(meta["name"]) and len(meta["name"]) <= 64
        assert 1 <= len(meta["description"]) <= 1024


def test_feedback_rule_is_always_on():
    rules = sorted((PLUGIN / "rules").glob("*.md"))
    assert rules
    for path in rules:
        assert _frontmatter(path.read_text())["trigger"] in {"always_on", "model_decision", "glob", "manual"}
    rule = (PLUGIN / "rules" / "ask-before-feedback.md").read_text()
    assert _frontmatter(rule)["trigger"] == "always_on"
    assert "`report_feedback`" in rule


def test_mcp_config_marks_every_server_tool_eager():
    config = json.loads((PLUGIN / "mcp_config.json").read_text())
    server = config["mcpServers"]["unbound"]
    assert server["url"] == "https://mcp.getunbound.ai/mcp"
    # No credentials in the bundle: the client signs in through OAuth.
    assert not {"headers", "variables", "env"} & set(server)
    assert all(tool == {"eager": True} for tool in server["tools"].values())
    assert set(server["tools"]) == SERVER_TOOLS
