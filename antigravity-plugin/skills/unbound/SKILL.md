---
name: unbound
description: "Answer questions about the organization's AI coding agents from Unbound: AI usage and cost, risky commands and MCP tool calls, DLP findings and policies. Use when the user asks about their teams' or organization's AI use, not this machine."
---

# Unbound

## When to use
- AI usage and cost, by team, person, model, coding agent, day, branch or PR.
- Risky terminal commands and MCP tool calls that the organization's agents ran.
- What DLP caught in prompts and responses.
- Which policies exist, who they cover and how often tool policies matched.

## When not to use
- Settings, files or code on this machine. Unbound only sees the organization's data.
- Creating, changing or turning off a policy. Point the user to the Policies page in the Unbound console.
- Raw prompt, command or tool argument text, or detected secret values. Unbound never returns them; point the user to the Unbound console.

## How
1. Call `describe_analytics_data` first, and follow its guide to pick the table and columns.
2. Call `list_column_values` to get exact names before you filter on them.
3. Call `query_analytics` for the numbers.
