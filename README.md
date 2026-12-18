# Unbound plugins for Google

Plugins that connect Google's coding agents to Unbound's MCP server.

| Folder | Plugin |
|---|---|
| `antigravity-plugin/` | Google Antigravity |
| `gemini-plugin/` | Gemini Agent (Gemini Enterprise) |
| `eval/` | The Golden Eval for Unbound's MCP server |

`AGENTS.md` tells the PR review bot what to check, above all in the daily hook sync PRs.

Neither plugin ships a skill for Unbound's tools: the MCP server carries those instructions. Antigravity's only skill
is `/unbound-login`, which signs the hook in. Each plugin folder is installed on its own, so it keeps its own copy of
the root `LICENSE`. Edit all three together; `pytest -q` fails if they differ.

Run the checks with `pytest -q`.
