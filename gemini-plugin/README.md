# Unbound plugin for Gemini Agent

Ask Gemini about your organization's AI use: risky commands and MCP tool calls, DLP findings, policies, and AI usage
and cost. The answers come from Unbound's MCP server (`https://mcp.getunbound.ai/mcp`), so they show only your own
organization's data.

## What is in it

| Path | What it does |
|---|---|
| `.gemini-plugin/plugin.json` | Name, description, version, the skill and the MCP config |
| `.mcp.json` | Connects the `unbound` MCP server over Streamable HTTP |
| `skills/unbound/SKILL.md` | When to use Unbound, the order to call its tools, Markdown answers, and asking before feedback |
| `LICENSE` | MIT |

`skills/unbound/SKILL.md` and `LICENSE` are copies of `shared/skills/unbound/SKILL.md` and the root `LICENSE`, the
same files the Antigravity plugin ships. Edit the source, then run `python scripts/sync_shared.py`. There are no hooks
and no rules files: Gemini runs in the cloud and runs no local commands, so the skill itself says to ask before
sending feedback.

## Sign-in

Unbound's MCP server is its own OAuth 2.1 server. Gemini signs in with a fixed client set up by an admin:

| Field | Value |
|---|---|
| Authorization URL | `https://mcp.getunbound.ai/authorize` |
| Token URL | `https://mcp.getunbound.ai/token` |
| Scope | `offline_access` |
| Redirect URI | `https://vertexaisearch.cloud.google.com/oauth-redirect` |

The user allows the connection in the Unbound console. Gemini gets a token for that user's organization; the plugin
holds no keys and no secrets.

## Tools

| Tool | Hint | What it does |
|---|---|---|
| `describe_analytics_data` | read-only | Lists the tables and columns the agent can read, and how to query them |
| `list_column_values` | read-only | Finds exact names (teams, people, models, policies) before a filter |
| `query_analytics` | read-only | Runs one read-only query |
| `report_feedback` | not destructive | Sends feedback to Unbound when an answer was wrong or missing, after the user says yes |

## Golden Eval

The Golden Eval is in the repo's `eval/` folder. It tests the shared skill, so it covers this plugin and the
Antigravity plugin. To run it in Gemini Agent: open Customize, then Plugins, then Discover. Install Unbound and sign
in. Type `/` to check that the Unbound skill is listed. Then send each prompt in `eval/golden.yaml` in a new chat,
send `follow_up` where a case has one, and mark each case against `expected`.

## Support

Write to support@unboundsecurity.ai.
