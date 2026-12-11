---
name: risky-agent-activity
description: Find high-risk terminal commands and MCP tool calls that the organization's coding agents ran, by person, team, agent or day. Use when the user asks what risky or dangerous things their AI agents did, or who ran them.
---

# Risky agent activity

## When to use
- "Which risky commands did our agents run this week?"
- "Who ran the most high-risk MCP tool calls?"
- "Is risky activity going up or down?"

## When not to use
- The user wants the command text or tool arguments. Unbound never returns raw content; point them to the Unbound console.
- The user asks what is blocked or allowed. Use the policy-review skill.
- The user asks about the code on their own machine. These tools only see the organization's Unbound data.

## How
1. Call `describe_analytics_data`. Agent tool calls are on `prompt_analytics_summary`, one row per call.
2. "High risk" means `risk_level` in ["High", "Critical"]. Add `tool_type` ["Terminal Command"] for commands, or ["MCP Tool"] for MCP tools.
3. For a person, team, agent or MCP server the user names, look up the exact value with `list_column_values` first. If the name fits more than one value, ask which one.
4. Run `query_analytics` with a date filter on the table's date column. "Last 7 days" is today minus 6 days through today.
5. To say whether something changed, query the earlier period too. Never state a change you did not query.

## Rules
- These tools only read data. Nothing here blocks, allows or changes anything.
- No rows means no data. Say so; do not report zero.
- If the tools cannot answer, or the user is unhappy with an answer, ask the user whether to send feedback to Unbound. Call `report_feedback` only if they say yes.
