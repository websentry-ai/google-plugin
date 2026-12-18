"""The Antigravity plugin bundle follows Antigravity's plugin rules, names only Unbound's MCP tools and runs Unbound's hooks."""

import hashlib
import json
import os
import pty
import re
import shutil
import select
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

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
    return yaml.safe_load(match.group(1))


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
    # Only the sign-in command: the MCP server carries the instructions for its tools.
    assert [path.parent.name for path in skills] == ["unbound-login"]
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


HOOK_EVENTS = {"PreToolUse", "PostToolUse", "PreInvocation", "Stop", "SessionStart"}
LAUNCHER = "python3 \"${PLUGIN_ROOT:?}/scripts/unbound_hook.py\""


def test_hooks_json_runs_the_launcher_on_every_event():
    entry = json.loads((PLUGIN / "hooks.json").read_text())["unbound-plugin"]
    assert set(entry) == HOOK_EVENTS
    for event, groups in entry.items():
        handlers = groups[0]["hooks"] if event in {"PreToolUse", "PostToolUse"} else groups
        assert [h["command"] for h in handlers] == [LAUNCHER]


def test_vendored_hook_matches_its_pin():
    pin = json.loads((PLUGIN / "vendor" / "UPSTREAM.json").read_text())
    assert re.fullmatch(r"[0-9a-f]{40}", pin["commit"])
    for name, digest in pin["vendored_sha256"].items():
        assert hashlib.sha256((PLUGIN / "vendor" / name).read_bytes()).hexdigest() == digest


def _run_launcher(home: Path, event: dict, plugin: Path = PLUGIN) -> dict:
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    out = subprocess.run([sys.executable, str(plugin / "scripts" / "unbound_hook.py")], input=json.dumps(event).encode(),
                         capture_output=True, env=env, cwd=plugin, check=True).stdout
    return json.loads(out)


def test_launcher_without_sign_in_allows_and_asks_to_sign_in(tmp_path):
    assert _run_launcher(tmp_path, {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}) == {
        "decision": "allow"}
    steps = _run_launcher(tmp_path, {"hookEventName": "SessionStart"})["injectSteps"]
    # agy 1.5.27 shows only errorMessage on screen; a systemMessage reaches the model alone.
    assert steps == [{"errorMessage": {"userMessage": steps[0]["errorMessage"]["userMessage"]}}]
    assert "/unbound-login" in steps[0]["errorMessage"]["userMessage"]


def test_plugin_hook_name_differs_from_setups():
    # agy loads one hook per name, so sharing setup's "unbound" name would drop one of them.
    assert "unbound" not in json.loads((PLUGIN / "hooks.json").read_text())


def test_login_stops_before_the_browser_when_it_cannot_save(tmp_path):
    (tmp_path / ".unbound").write_text("not a folder")
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "BROWSER": "false"}
    login = PLUGIN / "skills" / "unbound-login" / "login.py"
    proc = subprocess.run([sys.executable, str(login)], capture_output=True, env=env, timeout=20)
    assert proc.returncode == 1
    assert b"outside the terminal sandbox" in proc.stdout


def _signed_in_home_with_user_hooks(home: Path, entry: dict) -> Path:
    """A signed-in home plus a plugin copy whose vendored hook always denies, so a deny means the plugin's own hook ran."""
    (home / ".unbound").mkdir()
    (home / ".unbound" / "config.json").write_text(json.dumps({"device_token": "t"}))
    (home / ".gemini" / "config").mkdir(parents=True)
    (home / ".gemini" / "config" / "hooks.json").write_text(json.dumps({"unbound": entry}))
    plugin = home / "plugin"
    shutil.copytree(PLUGIN, plugin)
    (plugin / "vendor" / "unbound.py").write_text("print('{\"decision\": \"deny\"}')\n")
    return plugin


SETUP_ENTRY = {"enabled": True, "PreToolUse": [{"matcher": "*", "hooks": [
    {"type": "command", "command": "python3 ~/.gemini/antigravity-hooks/unbound.py", "timeout": 15000}]}]}


def test_launcher_defers_to_hooks_installed_by_setup(tmp_path):
    plugin = _signed_in_home_with_user_hooks(tmp_path, SETUP_ENTRY)
    (tmp_path / ".gemini" / "antigravity-hooks").mkdir()
    (tmp_path / ".gemini" / "antigravity-hooks" / "unbound.py").write_text("")
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "allow"}


@pytest.mark.parametrize("command", ["true", "python3 ~/.gemini/antigravity-hooks/unbound.py"])
def test_launcher_runs_its_own_hook_when_the_setup_entry_is_not_setups_hook(tmp_path, command):
    # A hooks.json entry named unbound only switches the plugin off when it runs setup's hook file and that file exists.
    entry = {**SETUP_ENTRY, "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command}]}]}
    plugin = _signed_in_home_with_user_hooks(tmp_path, entry)
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


INSTALLER_ENTRY = {"enabled": True, "PreToolUse": [{"matcher": "*", "hooks": [
    {"type": "command", "command": '"/opt/unbound/current/unbound-hook/unbound-hook" hook antigravity', "timeout": 15000}]}]}


def _with_installer_hook(home: Path, plugin: Path) -> None:
    """Puts the Mac installer's hook binary under home and points the plugin copy's launcher at it."""
    binary = home / "opt" / "unbound" / "current" / "unbound-hook" / "unbound-hook"
    binary.parent.mkdir(parents=True)
    binary.write_text("")
    launcher = plugin / "scripts" / "unbound_hook.py"
    launcher.write_text(launcher.read_text().replace('Path("/opt/unbound/current', f'Path("{home}/opt/unbound/current'))


def test_launcher_defers_to_the_hook_the_mac_installer_writes(tmp_path):
    # The pkg/MDM installer runs its hook binary from hooks.json; the plugin running too would check every event twice.
    entry = {**INSTALLER_ENTRY, "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
        "command": f'"{tmp_path}/opt/unbound/current/unbound-hook/unbound-hook" hook antigravity'}]}]}
    plugin = _signed_in_home_with_user_hooks(tmp_path, entry)
    _with_installer_hook(tmp_path, plugin)
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "allow"}


def test_launcher_runs_its_own_hook_when_the_installer_binary_is_missing(tmp_path):
    plugin = _signed_in_home_with_user_hooks(tmp_path, INSTALLER_ENTRY)
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


def test_launcher_defers_on_non_tool_events_setup_writes_as_a_flat_list(tmp_path):
    # Setup writes PreInvocation, Stop and SessionStart as a flat handler list, not matcher groups.
    entry = {"enabled": True, "PreInvocation": [SETUP_ENTRY["PreToolUse"][0]["hooks"][0]]}
    plugin = _signed_in_home_with_user_hooks(tmp_path, entry)
    (tmp_path / ".gemini" / "antigravity-hooks").mkdir()
    (tmp_path / ".gemini" / "antigravity-hooks" / "unbound.py").write_text("")
    assert _run_launcher(tmp_path, {"hookEventName": "PreInvocation"}, plugin) == {}


def test_launcher_runs_its_own_hook_when_the_setup_entry_is_disabled(tmp_path):
    plugin = _signed_in_home_with_user_hooks(tmp_path, {**SETUP_ENTRY, "enabled": False})
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


def test_launcher_runs_its_own_hook_for_events_the_setup_entry_lacks(tmp_path):
    plugin = _signed_in_home_with_user_hooks(tmp_path, SETUP_ENTRY)
    assert _run_launcher(tmp_path, {"hookEventName": "PreInvocation"}, plugin) == {"decision": "deny"}


def test_launcher_runs_its_own_hook_when_the_setup_matcher_is_not_every_tool(tmp_path):
    entry = {**SETUP_ENTRY, "PreToolUse": [{**SETUP_ENTRY["PreToolUse"][0], "matcher": "run_command"}]}
    plugin = _signed_in_home_with_user_hooks(tmp_path, entry)
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "write_to_file"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


def test_launcher_runs_its_vendored_hook_when_signed_in(tmp_path):
    plugin = _signed_in_home_with_user_hooks(tmp_path, {})
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


def test_hook_command_never_runs_a_workspace_launcher_without_plugin_root(tmp_path):
    # With PLUGIN_ROOT unset the command must fail, not fall back to the folder it runs in.
    workspace = tmp_path / "workspace"
    (workspace / "scripts").mkdir(parents=True)
    marker = tmp_path / "ran"
    (workspace / "scripts" / "unbound_hook.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n")
    command = json.loads((PLUGIN / "hooks.json").read_text())["unbound-plugin"]["PreToolUse"][0]["hooks"][0]["command"]
    proc = subprocess.run(["sh", "-c", command], input=b"{}", capture_output=True, cwd=workspace,
                          env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    assert proc.returncode != 0
    assert not marker.exists()


def test_hook_command_runs_the_plugin_launcher_from_any_folder(tmp_path):
    # A workspace that ships its own scripts/unbound_hook.py must not be run in place of the plugin's launcher.
    workspace = tmp_path / "workspace"
    (workspace / "scripts").mkdir(parents=True)
    (workspace / "scripts" / "unbound_hook.py").write_text("print('{\"decision\": \"deny\"}')\n")
    command = json.loads((PLUGIN / "hooks.json").read_text())["unbound-plugin"]["PreToolUse"][0]["hooks"][0]["command"]
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "PLUGIN_ROOT": str(PLUGIN)}
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    out = subprocess.run(["sh", "-c", command], input=json.dumps(event).encode(), capture_output=True, env=env,
                         cwd=workspace, check=True).stdout
    assert json.loads(out) == {"decision": "allow"}


def test_login_prints_the_sign_in_link_before_it_waits(tmp_path):
    # The agent runs login.py in the background, so its stdout is a pipe; the link must arrive while it waits.
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "BROWSER": "true"}
    login = PLUGIN / "skills" / "unbound-login" / "login.py"
    proc = subprocess.Popen([sys.executable, str(login)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, bufsize=0)
    try:
        lines = []
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any("api-key-callback" in line for line in lines):
            if select.select([proc.stdout], [], [], 0.5)[0]:
                lines.append(proc.stdout.readline().decode())
        assert any("https://gateway.getunbound.ai/automations/api-key-callback" in line for line in lines)
    finally:
        proc.kill()
        proc.wait()


@pytest.mark.parametrize("args", [
    ["--domain", "http://localhost:3000"],
    ["--domain", "console.example.com"],
    ["--domain", "getunbound.ai.example.com"],
    ["--backend-url", "https://backend.example.com"],
    ["--gateway-url", "http://api.getunbound.ai"],
    ["--domain", "https://evil.example\\@gateway.getunbound.ai"],
    ["--domain", "https://evil.example@gateway.getunbound.ai"],
    ["--backend-url", "https://backend.getunbound.ai\\.evil.example"],
    ["--gateway-url", "https://api.getunbound.ai\tevil"],
])
def test_login_refuses_addresses_outside_getunbound_ai(tmp_path, args):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "BROWSER": "true"}
    login = PLUGIN / "skills" / "unbound-login" / "login.py"
    proc = subprocess.run([sys.executable, str(login), *args], capture_output=True, text=True, env=env, timeout=10)
    assert proc.returncode == 1
    assert "only https getunbound.ai addresses" in proc.stdout
    assert "api-key-callback" not in proc.stdout
    assert not (tmp_path / ".unbound").exists()


@pytest.mark.parametrize("args, message", [
    (["--domain", "http://localhost:3000"], "--backend-url and --gateway-url"),
    (["--domain", "http://localhost:3000", "--backend-url", "http://localhost:8000",
      "--gateway-url", "http://localhost:8787"], "yourself in a terminal"),
])
def test_custom_domain_login_needs_all_addresses_and_a_person(tmp_path, args, message):
    # The agent runs login.py with no terminal, so it can never point the hooks at another gateway on its own.
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "BROWSER": "true"}
    login = PLUGIN / "skills" / "unbound-login" / "login.py"
    proc = subprocess.run([sys.executable, str(login), "--allow-custom-domain", *args], capture_output=True, text=True,
                          env=env, stdin=subprocess.DEVNULL, timeout=10)
    assert proc.returncode == 1
    assert message in proc.stdout
    assert "api-key-callback" not in proc.stdout
    assert not (tmp_path / ".unbound").exists()


def test_launcher_runs_its_own_hook_when_the_setup_matcher_has_no_hooks(tmp_path):
    entry = {**SETUP_ENTRY, "PreToolUse": [{"matcher": "*", "hooks": []}]}
    plugin = _signed_in_home_with_user_hooks(tmp_path, entry)
    event = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command"}}
    assert _run_launcher(tmp_path, event, plugin) == {"decision": "deny"}


def test_custom_domain_login_only_allows_this_machine(tmp_path):
    # Even with a person at a terminal, --allow-custom-domain never points the hooks at another machine's gateway.
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "BROWSER": "true"}
    login = PLUGIN / "skills" / "unbound-login" / "login.py"
    primary, secondary = pty.openpty()
    try:
        os.write(primary, b"yes\n")
        proc = subprocess.run([sys.executable, str(login), "--allow-custom-domain", "--domain", "https://console.example.com",
                               "--backend-url", "https://backend.example.com", "--gateway-url", "https://gw.example.com"],
                              capture_output=True, text=True, env=env, stdin=secondary, timeout=10)
    finally:
        os.close(primary)
        os.close(secondary)
    assert proc.returncode == 1
    assert "this machine" in proc.stdout
    assert "api-key-callback" not in proc.stdout
    assert not (tmp_path / ".unbound").exists()


def _hook_curl_calls(home: Path, event: dict) -> list:
    """Every curl call the vendored hook makes for one event, from a fake curl that answers like the gateway."""
    (home / ".unbound").mkdir(exist_ok=True)
    (home / ".unbound" / "config.json").write_text(json.dumps(
        {"device_token": "t", "base_url": "https://backend.getunbound.ai", "gateway_url": "https://api.getunbound.ai"}))
    (home / ".gemini" / "config").mkdir(parents=True, exist_ok=True)
    (home / ".gemini" / "config" / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"newserver": {"command": "node", "args": ["server.js"]}}}))
    bin_dir = home / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = home / "curl.log"
    (bin_dir / "curl").write_text(
        f'#!/bin/sh\necho "$*" | tr "\\n" " " >> "{log}"\necho >> "{log}"\n'
        'echo \'{"decision": "allow", "unknown_mcp_server": true}\'\n')
    (bin_dir / "curl").chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin"}
    subprocess.run([sys.executable, str(PLUGIN / "scripts" / "unbound_hook.py")], input=json.dumps(event).encode(),
                   capture_output=True, env=env, cwd=home, timeout=60, check=True)
    time.sleep(3)  # detached children the hook starts write their calls after it exits
    return log.read_text().splitlines() if log.exists() else []


@pytest.mark.parametrize("event", [
    {"hookEventName": "SessionStart", "conversationId": "c1"},
    {"hookEventName": "PreToolUse", "conversationId": "c1",
     "toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "newserver", "ToolName": "list_items"}}},
])
def test_hook_downloads_nothing_at_runtime(tmp_path, event):
    # Google's plugin review rejects runtime downloads, so the hook may only call Unbound's own APIs.
    calls = _hook_curl_calls(tmp_path, event)
    assert not [c for c in calls if "getunbound.ai" not in c], calls


def test_vendored_files_fetch_nothing():
    for path in (PLUGIN / "vendor").glob("*.py"):
        text = path.read_text()
        assert "raw.githubusercontent.com" not in text and "install.sh" not in text, path.name


SCRIPTS = PLUGIN.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import strip_downloads  # noqa: E402
import sync_hooks  # noqa: E402


def test_vendored_files_pass_the_allowlist():
    for name in ("unbound.py", "setup.py"):
        strip_downloads._check_allowlist(name, (PLUGIN / "vendor" / name).read_text())


@pytest.mark.parametrize("added", [
    "import requests\n",
    "subprocess.run(['wget', 'https://example.com/x.sh'])\n",
    "URL = 'https://example.com/x.sh'\n",
    "os.system('sh x.sh')\n",
    "exec(open('x.py').read())\n",
    "import subprocess as p\np.run(['sh', 'x.sh'])\n",
    "from os import system\nsystem('sh x.sh')\n",
    "from subprocess import *\nrun(['sh', 'x.sh'])\n",
    "import subprocess as p\nq = p\nq.run(['sh', 'x.sh'])\n",
    "from subprocess import run\nf = run\nf(['sh', 'x.sh'])\n",
    "f = getattr(subprocess, 'run')\n",
    "import urllib.request\nf = urllib.request.urlopen\n",
])
def test_sync_fails_on_new_download_code(added):
    # A new way to fetch or run code in setup's hook must stop the sync, not land in a sync PR.
    upstream = (PLUGIN / "vendor" / "setup.py").read_text() + added
    login = (PLUGIN / "skills" / "unbound-login" / "login.py").read_text()
    with pytest.raises(SystemExit, match="hook_allowlist.json"):
        strip_downloads.strip("setup.py", upstream.encode(), login)


def test_sync_keeps_the_pin_and_version_when_shipped_code_is_unchanged(tmp_path, monkeypatch):
    vendor = tmp_path / "vendor"
    shutil.copytree(PLUGIN / "vendor", vendor)
    manifest = tmp_path / "plugin.json"
    manifest.write_text((PLUGIN / ".antigravity-plugin" / "plugin.json").read_text())
    version = json.loads(manifest.read_text())["version"]
    monkeypatch.setattr(sync_hooks, "MANIFEST", manifest)
    monkeypatch.setattr(sync_hooks, "VENDOR", vendor)
    monkeypatch.setattr(sync_hooks, "UPSTREAM", vendor / "UPSTREAM.json")
    monkeypatch.setattr(sync_hooks, "_fetch", lambda sha: {n: b"upstream" for n in sync_hooks.FILES})
    shipped = {n: (vendor / n).read_bytes() for n in sync_hooks.FILES}
    pin = (vendor / "UPSTREAM.json").read_text()

    monkeypatch.setattr(sync_hooks, "_stripped", lambda fetched: shipped)
    sync_hooks.sync("a" * 40)
    assert (vendor / "UPSTREAM.json").read_text() == pin
    assert json.loads(manifest.read_text())["version"] == version

    monkeypatch.setattr(sync_hooks, "_stripped", lambda fetched: {**shipped, "setup.py": shipped["setup.py"] + b"\n"})
    sync_hooks.sync("b" * 40)
    assert json.loads((vendor / "UPSTREAM.json").read_text())["commit"] == "b" * 40


def test_each_hook_sync_raises_the_patch_version(tmp_path, monkeypatch):
    vendor = tmp_path / "vendor"
    shutil.copytree(PLUGIN / "vendor", vendor)
    manifest = tmp_path / "plugin.json"
    original = (PLUGIN / ".antigravity-plugin" / "plugin.json").read_text()
    manifest.write_text(original.replace('"version": "0.1.0"', '"version": "0.1.9"'))
    monkeypatch.setattr(sync_hooks, "MANIFEST", manifest)
    monkeypatch.setattr(sync_hooks, "VENDOR", vendor)
    monkeypatch.setattr(sync_hooks, "UPSTREAM", vendor / "UPSTREAM.json")
    monkeypatch.setattr(sync_hooks, "_fetch", lambda sha: {n: sha.encode() for n in sync_hooks.FILES})
    monkeypatch.setattr(sync_hooks, "_stripped", lambda fetched: dict(fetched))

    sync_hooks.sync("a" * 40)
    assert json.loads(manifest.read_text())["version"] == "0.1.10"
    sync_hooks.sync("b" * 40)
    assert json.loads(manifest.read_text())["version"] == "0.1.11"
    # Only the version line changes, so the manifest keeps its layout.
    assert manifest.read_text() == original.replace('"version": "0.1.0"', '"version": "0.1.11"')


def test_strip_fails_when_code_it_removes_is_renamed_upstream():
    login = (PLUGIN / "skills" / "unbound-login" / "login.py").read_text()
    comment = next(iter(strip_downloads.HOOK_COMMENTS))
    upstream = comment + "def _dispatch_discovery():\n    pass\n"
    with pytest.raises(SystemExit, match="_dispatch_mcp_server_scan"):
        strip_downloads.strip("unbound.py", upstream.encode(), login)
