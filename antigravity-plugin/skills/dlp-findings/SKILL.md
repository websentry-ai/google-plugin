---
name: dlp-findings
description: Summarize what Unbound's DLP guardrails caught in prompts and responses, by type, team, person, application or day. Use when the user asks about sensitive data, secrets or PII sent to AI tools, or what DLP found.
---

# DLP findings

## When to use
- "What did DLP catch in the last 30 days?"
- "Which teams send the most secrets to AI tools?"
- "How many PII findings did we have last week?"

## When not to use
- The user wants the detected values or the prompt text. Unbound never returns them; point them to the Unbound console.
- The user asks which DLP policies exist or who they cover. Use the policy-review skill.
- The user wants a hit count for a tool policy. Tool policy matches are on a different table; use the policy-review skill.

## How
1. Call `describe_analytics_data` and use `guardrail_findings_summary`, one row per finding.
2. Count findings with count(`action`), and filter `finding_status` in ["real"] to count them as the console does. `guardrail_name` is PII or Secrets; `entity_type` is the kind of value found.
3. Findings have no timestamp. Count them by day at the finest, and filter on the date column with ">=" and "<=".
4. Look up exact values (teams, people, entity types) with `list_column_values` before you filter on them.
5. Run `query_analytics`. Group by the columns the user asked about, and use top_n for "top" questions.

## Rules
- These tools only read data. Nothing here blocks, allows or changes anything.
- No rows means no data. Say so; do not report zero.
- If the tools cannot answer, or the user is unhappy with an answer, ask the user whether to send feedback to Unbound. Call `report_feedback` only if they say yes.
