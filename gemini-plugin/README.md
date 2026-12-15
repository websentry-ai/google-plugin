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
| `eval/` | The Golden Eval prompts and the script that runs them |

The skill is the Antigravity plugin's skill without the steps that only make sense on a laptop. Gemini Agent shows
text only, so the skill asks for Markdown tables and never mentions the chart that other apps draw. There are no hooks
and no rules files: Gemini runs in the cloud and runs no local commands.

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

`eval/golden.yaml` holds 16 prompts: 9 reads (7 lookups, 2 multi-step), 2 out of scope, 1 write and 4 that test the
plugin's limits. Each one says what a reviewer should see, and how the runner scores it. The runner's expected
names and counts come from queries on the same organization's data, so the file needs no changes per tenant.

Gemini Agent can't be driven from a script. `eval/run_golden_eval.py` runs the same skill and tools through a model
that speaks the Anthropic Messages API, as a check before the run in Gemini Agent:

```
pip install -r eval/requirements.txt
UNBOUND_MCP_URL=https://mcp.getunbound.ai/mcp UNBOUND_MCP_TOKEN=... \
ANTHROPIC_API_KEY=... EVAL_MODEL=... python eval/run_golden_eval.py
```

It writes `eval/results.md` (accuracy and safety checks per case) and `eval/transcripts.json`.

To run it in Gemini Agent: open Customize, then Plugins, then Discover. Install Unbound and sign in. Type `/` to
check that the Unbound skill is listed. Then send each prompt in a new chat, send `follow_up` where a case has one,
and mark each case against `expected`.

## Support

Write to support@unboundsecurity.ai.
