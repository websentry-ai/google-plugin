---
name: policy-review
description: Explain the organization's Unbound policies, who each one covers and how often tool policies matched. Use when the user asks what is blocked, warned on or audited, which policies apply to a group, or which policies fire most.
---

# Policy review

## When to use
- "What do we block for MCP tools?"
- "Which policies apply to the Contractors group?"
- "Which tool policies matched the most this month?"
- "Do we have a DLP policy on prompts?"

## When not to use
- The user wants to create, change or turn off a policy. These tools cannot change policies; point them to the Policies page in the Unbound console.
- The user asks about settings on their own machine. Policies come from Unbound, not local settings.
- The user wants regex patterns, ban lists, allowed model names or the enforcement message. Unbound does not return them; point them to the Policies page.

## How
1. Call `describe_analytics_data`.
2. There are two kinds of policy. Tool policies (terminal commands, MCP tools) are on `command_policies_summary`. DLP, model, cost, repository and account policies are on `gateway_policies_summary`. A question about "our policies" needs both.
3. For a group, take the policy names that cover it from `command_policy_scope_summary`, then their details from each kind's own table.
4. For how often tool policies matched, use `command_policy_hits_summary`. Gateway policies have no rows there, so never call one unused because of that.
5. When the user describes a policy ("the Slack block"), find its `policy_name` and filter on that.

## Rules
- These tools only read data. Nothing here blocks, allows or changes anything.
- A policy applies to everyone when `applies_to` is "All users".
- If the tools cannot answer, or the user is unhappy with an answer, ask the user whether to send feedback to Unbound. Call `report_feedback` only if they say yes.
