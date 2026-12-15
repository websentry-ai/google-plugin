# Unbound plugins for Google

Plugins that connect Google's coding agents to Unbound's MCP server.

| Folder | Plugin |
|---|---|
| `antigravity-plugin/` | Google Antigravity |
| `gemini-plugin/` | Gemini Agent (Gemini Enterprise) |
| `shared/` | Files both plugins ship: the `unbound` skill |
| `eval/` | The Golden Eval for the shared skill |

Each plugin folder is installed on its own, so it keeps its own copy of the shared skill and the `LICENSE`. Edit
`shared/` or the root `LICENSE`, then run `python scripts/sync_shared.py` to update both plugins. `pytest -q` fails
if a copy is out of date.

Run the checks with `pytest -q`.
