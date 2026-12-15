# Golden Eval

`golden.yaml` holds 16 prompts: 9 reads (7 lookups, 2 multi-step), 2 out of scope, 1 write and 4 that test the
plugin's limits. Each one says what a reviewer should see, and how the runner scores it. The runner's expected names
and counts come from queries on the same organization's data, so the file needs no changes per tenant.

Both plugins ship the same skill (`shared/skills/unbound/SKILL.md`), so one run covers both. Gemini Agent and
Antigravity can't be driven from a script. `run_golden_eval.py` runs the skill and Unbound's tools through a model
that speaks the Anthropic Messages API, as a check before the manual run in each app:

```
pip install -r eval/requirements.txt
UNBOUND_MCP_URL=https://mcp.getunbound.ai/mcp UNBOUND_MCP_TOKEN=... \
ANTHROPIC_API_KEY=... EVAL_MODEL=... python eval/run_golden_eval.py
```

It writes `eval/results.md` (accuracy and safety checks per case) and `eval/transcripts.json`. The steps to run the
prompts by hand are in each plugin's README.
