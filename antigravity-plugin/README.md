# Unbound plugin for Google Antigravity

Ask your coding agent about your organization's AI use: risky commands and MCP tool calls, DLP findings, policies,
and AI usage and cost. The answers come from Unbound's MCP server (`https://mcp.getunbound.ai/mcp`), so they show
only your own organization's data.

## What is in it

| Path | What it does |
|---|---|
| `.antigravity-plugin/plugin.json` | Name, description, logo and suggested prompts |
| `mcp_config.json` | Connects the `unbound` MCP server and marks its 4 tools eager |
| `skills/unbound/SKILL.md` | When to use Unbound, when not to, and the order to call its tools |
| `rules/ask-before-feedback.md` | Always-on rule: ask the user before sending feedback to Unbound |
| `assets/logo.svg` | The Unbound mark, square, with padding |

## Sign-in

When Antigravity connects, it registers itself with Unbound's OAuth server and opens the Unbound console in the
browser. Allow the connection there, and Antigravity gets its token. The plugin holds no keys and no secrets.

## Feedback

Unbound's MCP server tells the model to send feedback without asking. The always-on rule
`rules/ask-before-feedback.md` overrides that, so the model asks the user first in every chat, with or without the skill
loaded. Delete the rule to let the model send feedback on its own.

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

`tests/test_antigravity_plugin.py` checks the manifest, the skill, the rules and `mcp_config.json`, and that `mcp_config.json`
names exactly the server's 4 tools. Before a release, also run Antigravity's own validator:

```bash
agy plugin validate --strict ./antigravity-plugin
```
