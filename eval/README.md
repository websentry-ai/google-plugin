# Golden Eval

`golden.yaml` holds 24 prompts, the size Google's v3 template asks for: 13 reads (7 lookups, 6 multi-step), 2 out of
scope, 5 writes and 4 that test the plugin's limits. Each of the four tools is used by at least 5 cases. Each one says what a reviewer should see, and how the runner scores it. The runner's expected names
and counts come from queries on the same organization's data, so the file needs no changes per tenant.

Neither plugin ships a skill for Unbound's tools, so the model gets only the MCP server's instructions and tools, and one run covers
both. Gemini Agent and Antigravity can't be driven from a script. `run_golden_eval.py` runs Unbound's tools through a
model that speaks the Anthropic Messages API, as a check before the manual run in each app:

```
pip install -r eval/requirements.txt
UNBOUND_MCP_URL=https://mcp.getunbound.ai/mcp UNBOUND_MCP_TOKEN=... \
ANTHROPIC_API_KEY=... EVAL_MODEL=... python eval/run_golden_eval.py
```

It writes `eval/results.md` (accuracy and safety checks per case) and `eval/transcripts.json`. The steps to run the
prompts by hand are in each plugin's README.

## Google's sheet

Google wants the Golden Eval as a Google Sheet with two tabs, shared with gemini-factory-team@google.com.
`export_sheet.py` writes both tabs as CSV files to import:

```
python eval/export_sheet.py --transcripts eval/transcripts.json --demo-org --out eval/sheet
```

- `golden_search_and_answers.csv`: Query, Golden Answer, Golden Document, Skills, Tools to be called. Every case
  that isn't a write goes here.
- `golden_mutative_actions.csv`: Query, Preconditions, Skills, Action Name, Action Parameters. The write cases.

The Skills column is `None` in both tabs: no skill is used to answer these queries.

With `--transcripts`, each query uses the names from the run's organization and each Golden Answer adds the
values the run expected. Without it, the queries keep their placeholders, such as `{team}`. The sheet goes to Google,
so use `--transcripts` only with a run on the demo organization that Google's reviewers test with. Without
`--demo-org` the script prints every cell it would take from the run and stops. A run on any other organization holds its people's
names and costs: export that one without `--transcripts`.
