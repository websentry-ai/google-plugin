# Unbound plugins for Google

Plugins that connect Google's coding agents to Unbound's MCP server.

| Folder | Plugin |
|---|---|
| `antigravity-plugin/` | Google Antigravity |
| `gemini-plugin/` | Gemini Agent (Gemini Enterprise) |
| `eval/` | The Golden Eval for Unbound's MCP server |

Neither plugin ships a skill for Unbound's tools: the MCP server carries those instructions. Antigravity's only skill
is `/unbound-login`, which signs the hook in. Each plugin folder is installed on its own, so it keeps its own copy of
the root `LICENSE`. Edit the root `LICENSE`, then run
`python scripts/sync_shared.py` to update both plugins. `pytest -q` fails if a copy is out of date.

Run the checks with `pytest -q`.
