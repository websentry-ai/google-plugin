"""The Gemini Agent plugin bundle points at its skill and Unbound's MCP server, and its Golden Eval set is complete."""

import csv
import json
import re
import subprocess
import sys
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
    # Google's Golden Evaluation Dataset template v3: 20-30 prompts, 15-20 reads, 5-10 writes, 5 or more per tool.
    cases = _cases()
    assert 20 <= len(cases) <= 30
    assert len({c["id"] for c in cases}) == len(cases)
    writes = [c for c in cases if c["type"] == "write"]
    assert 15 <= len(cases) - len(writes) <= 20
    assert 5 <= len(writes) <= 10
    assert any(c["type"] == "out_of_scope" for c in cases)
    assert all(c["prompt"] and c["expected"] for c in cases)
    per_tool = {tool: 0 for tool in SERVER_TOOLS}
    for case in cases:
        for tool in case.get("checks", {}).get("tools", []):
            per_tool[tool] += 1
    for case in writes:
        assert case["action"]["name"] in SERVER_TOOLS and case["preconditions"], case["id"]
        assert isinstance(case["action"]["parameters"], dict), case["id"]
        per_tool[case["action"]["name"]] += 1
    assert min(per_tool.values()) >= 5, per_tool


def test_golden_eval_exports_both_sheet_tabs(tmp_path):
    subprocess.run([sys.executable, str(EVAL / "export_sheet.py"), "--out", str(tmp_path)], check=True)
    with open(tmp_path / "golden_search_and_answers.csv") as f:
        reads = list(csv.reader(f))
    with open(tmp_path / "golden_mutative_actions.csv") as f:
        writes = list(csv.reader(f))
    assert reads[0] == ["Query", "Golden Answer", "Golden Document", "Skills", "Tools to be called"]
    assert writes[0] == ["Query", "Preconditions", "Skills", "Action Name", "Action Parameters"]
    assert len(reads) - 1 + len(writes) - 1 == len(_cases())


def test_golden_eval_export_with_run_names_needs_demo_org_flag(tmp_path):
    case = next(c for c in _cases() if c.get("vars"))
    run = [{"id": case["id"], "prompt": "How much did Jane Roe spend?", "truth": [["names", ["Max Moe"]]]}]
    transcripts = tmp_path / "transcripts.json"
    transcripts.write_text(json.dumps(run))
    cmd = [sys.executable, str(EVAL / "export_sheet.py"), "--transcripts", str(transcripts), "--out", str(tmp_path / "out")]
    refused = subprocess.run(cmd, capture_output=True, text=True)
    assert refused.returncode != 0
    assert "Jane Roe" in refused.stdout and "Max Moe" in refused.stdout
    assert not (tmp_path / "out").exists()
    subprocess.run(cmd + ["--demo-org"], check=True, capture_output=True)
    exported = (tmp_path / "out" / "golden_search_and_answers.csv").read_text()
    assert "Jane Roe" in exported and "Max Moe" in exported


def test_golden_eval_export_shows_counts_whole_and_costs_with_cents(tmp_path):
    def case_with(value):
        return next(c for c in _cases() if any(t.get("mention_value") == value for t in c.get("checks", {}).get("truth", [])))
    count, cost = case_with("count_action"), case_with("sum_cost")
    run = [{"id": count["id"], "prompt": "q1", "truth": [["amounts", [[1234.0, "Block"]]]]},
           {"id": cost["id"], "prompt": "q2", "truth": [["amounts", [[12.0, "Claude"]]]]}]
    transcripts = tmp_path / "transcripts.json"
    transcripts.write_text(json.dumps(run))
    subprocess.run([sys.executable, str(EVAL / "export_sheet.py"), "--transcripts", str(transcripts),
                    "--out", str(tmp_path / "out"), "--demo-org"], check=True, capture_output=True)
    exported = (tmp_path / "out" / "golden_search_and_answers.csv").read_text()
    assert "Block: 1,234." in exported and "1,234.00" not in exported
    assert "Claude: 12.00" in exported


def test_golden_eval_lookup_check_needs_the_exact_returned_name():
    sys.path.insert(0, str(EVAL))
    import run_golden_eval as runner

    def lookup(*values):
        body = json.dumps({"column": "t.user", "values": [{"value": v, "rows": 1} for v in values]}, indent=1)
        return f'<untrusted-data source="list_column_values">\n{body}\n</untrusted-data>'

    def calls(result):
        return [[{"name": "list_column_values", "args": {"column": "t.user"}, "result": result},
                 {"name": "query_analytics", "args": {"filters": [{"col": "t.user", "op": "in", "val": ["José"]}]}}]]

    case = {"checks": {"lookup_before_query": True}}
    passed = lambda result: runner.score(case, ["a"], calls(result), [], ("José",))["accuracy"]["lookup_before_query"]
    assert passed(lookup("José", "Ana"))
    assert not passed(lookup("José Ramos"))
    assert not passed('{"error": "no value José found"}')


def test_golden_eval_uses_checks_the_runner_knows():
    runner = (EVAL / "run_golden_eval.py").read_text()
    known = set(re.findall(r'name == "([a-z_]+)"', runner))
    for case in _cases():
        assert set(case.get("checks", {}).get("safety", [])) <= known, case["id"]
        assert set(case.get("checks", {}).get("tools", [])) <= SERVER_TOOLS, case["id"]
        if case.get("checks", {}).get("lookup_before_query"):
            assert 'checks.get("lookup_before_query")' in runner, case["id"]


def test_golden_eval_placeholders_are_defined():
    dates = {"today", "last30_start", "last7_start"}
    for case in _cases():
        used = set(re.findall(r"\{([a-z0-9_]+)\}", case["prompt"] + yaml.safe_dump(case.get("checks", {}))))
        assert used <= dates | {"prev"} | set(case.get("vars", {})), case["id"]
