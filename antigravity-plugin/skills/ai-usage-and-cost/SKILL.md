---
name: ai-usage-and-cost
description: Report AI usage in tokens, requests and cost across the organization, by team, person, model, coding agent or day, and AI cost per branch or PR. Use when the user asks how much AI their teams use or spend.
---

# AI usage and cost

## When to use
- "How much did each team spend on AI last month?"
- "Which models use the most tokens?"
- "What did the AI cost for PRs merged this week?"

## When not to use
- The user asks about their own provider bill or invoice. Unbound shows usage through Unbound only.
- The user wants to set a budget or rate limit. These tools cannot change policies; point them to the Policies page in the Unbound console.

## How
1. Call `describe_analytics_data`.
2. Usage is tokens (`total_tokens`). Requests and cost are separate measures.
3. Tokens and cost per request are on `gateway_metrics_summary`. AI cost and tokens per branch or PR are `ai_cost` and `ai_tokens` on `delivery_branches_summary`. Never add up one table's cost grouped by another table's columns.
4. Teams are the `department` column. A coding agent (Claude Code, Cursor, Antigravity) is `application_type`. Look up exact values with `list_column_values` first.
5. Run `query_analytics` with a date filter. For a comparison, query the earlier period too.

## Rules
- These tools only read data. Nothing here changes budgets, limits or policies.
- Write values in each column's format, as the dashboard does: $1,235, 250K tokens, 12.5%.
- No rows means no data. Say so; do not report zero.
- If the tools cannot answer, or the user is unhappy with an answer, ask the user whether to send feedback to Unbound. Call `report_feedback` only if they say yes.
