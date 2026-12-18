# Unbound plugin for Google Antigravity

Ask your coding agent about your organization's AI use: risky commands and MCP tool calls, DLP findings, policies,
and AI usage and cost. The answers come from Unbound's MCP server (`https://mcp.getunbound.ai/mcp`), so they show
only your own organization's data.

## What is in it

| Path | What it does |
|---|---|
| `.antigravity-plugin/plugin.json` | Name, description, logo and suggested prompts |
| `mcp_config.json` | Connects the `unbound` MCP server and marks its 4 tools eager |
| `rules/ask-before-feedback.md` | Always-on rule: ask the user before sending feedback to Unbound |
| `hooks.json` | Runs Unbound's hook on `PreToolUse`, `PostToolUse`, `PreInvocation`, `Stop` and `SessionStart` |
| `scripts/unbound_hook.py` | Picks which hook runs for each event (see Hooks) |
| `skills/unbound-login/` | `/unbound-login`: signs this machine in to Unbound in the browser |
| `vendor/` | `unbound.py` and `setup.py` from `websentry-ai/setup` with every download removed, pinned in `vendor/UPSTREAM.json` |
| `assets/logo.svg` | The Unbound mark, square, with padding |

## Sign-in

When Antigravity connects, it registers itself with Unbound's OAuth server and opens the Unbound console in the
browser. Allow the connection there, and Antigravity gets its token. The plugin holds no keys and no secrets.

## Hooks

The plugin runs the same hook as Unbound's Antigravity setup script. It checks terminal commands, file reads and
edits, MCP calls and prompts against the organization's policies, and sends each event to the Unbound dashboard.

For each event, `scripts/unbound_hook.py` does one of these:

1. If `~/.gemini/config/hooks.json` already has an enabled `unbound` entry with a hook for this event on every tool (setup script or MDM), it allows the event and
   lets that entry run, so no event is counted twice.
2. If the machine isn't signed in, it allows the event. At the start of each conversation it tells the user to run
   `/unbound-login`.
3. Otherwise it runs `vendor/unbound.py`, the copy pinned in `vendor/UPSTREAM.json`.

The hook downloads and runs nothing at runtime. It calls only Unbound's own APIs.

The hook needs Python 3 and curl. It fails open when Unbound can't be reached, and a user can turn the plugin off,
so treat it as a trial path, not enforcement. For enforcement, install the hooks through MDM.

`vendor/` is never edited by hand. The `sync-hooks` workflow checks `websentry-ai/setup`'s `main` every day. If the
shipped code changed, it opens a PR that copies the new files, removes their runtime downloads with
`scripts/strip_downloads.py`, records the SHA-256 of both and raises the plugin's patch version (0.1.0 to 0.1.1). The
sync also fails if the stripped code reads a name that is no longer defined. The setup script's own discovery download and its hook
installer are left out. The sync fails, and opens no PR, if setup adds an import, a process, network or exec call, or a
non-Unbound URL that `scripts/hook_allowlist.json` doesn't list. Review the new code, and add it to that file only if it
talks to Unbound alone. A listed call can still be given new arguments, so review each sync PR's diff before merging.
To sync by hand:

```bash
python3 scripts/sync_hooks.py           # newest commit on setup's main
python3 scripts/sync_hooks.py --check   # vendored files are the pinned commit's, stripped
```

## Feedback

Unbound's MCP server tells the model to send feedback without asking. The always-on rule
`rules/ask-before-feedback.md` overrides that, so the model asks the user first in every chat. Delete the rule to let the model send feedback on its own.

## Tools

| Tool | What it does |
|---|---|
| `describe_analytics_data` | Lists the tables and columns the agent can read, and how to query them |
| `list_column_values` | Finds exact names (teams, people, models, policies) before a filter |
| `query_analytics` | Runs one read-only query |
| `report_feedback` | Sends feedback to Unbound when an answer was wrong or missing, after the user says yes |

All 4 tools are marked `"eager": true`. Antigravity loads MCP tools lazily by default: the model sees only tool
names and calls them through `call_mcp_tool` after it reads each schema from disk. An eager tool's full schema goes
to the model on every turn, so it can call the tool directly, at the cost of more tokens
([Antigravity MCP docs](https://antigravity.google/docs/mcp)). Unbound has only 4 tools, so the extra cost is small.

## Checks

`tests/test_antigravity_plugin.py` checks the manifest, the login skill, the rules and `mcp_config.json`, and that `mcp_config.json`
names exactly the server's 4 tools. It also runs the hook launcher and checks the vendored files against
their pinned SHA-256. Before a release, also run Antigravity's own validator:

```bash
agy plugin validate --strict ./antigravity-plugin
```
