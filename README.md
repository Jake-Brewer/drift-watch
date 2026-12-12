# Drift Watch

**Which households do I need to call this week?**

A Claude Code plugin for a financial advisor. It compares each household's stock, bond and cash mix with its target, and says who to call.

## What it will answer

![Dana Sample Household is 11.2 points over on stocks: CALL. Lee Example Household is within 2.5 points: NO CALL](docs/img/drift.svg)

## How it works

![The advisor asks, a skill guides Claude, and narrow tools read Salesforce and Snowflake. A draft follow-up with human approval is planned.](docs/img/flow.svg)

- **Code does the math.** The AI explains the numbers and never works them out.
- **Read only.** No tool can trade or change a record.
- **One settings file per firm.** A different limit needs no code change. Each firm also has its own sign-in folder, audit log and Snowflake login (user, role, key and table); in this demo the two firms still share one Salesforce login, which is a Read Only user so Salesforce itself refuses writes.

## Install

```
claude plugin marketplace add Jake-Brewer/drift-watch
claude plugin install drift-watch@drift-watch
```

Firms share the skill and plugin; each keeps its own data and logins. See [onboarding a firm](docs/ONBOARDING.md).

## Status

In development. Working now: two read-only tools, the skill, per-firm limits and an audit log. An offline check of the decisions (`uv run tests/check.py`) runs before the demo starts. Next: a follow-up draft with human approval. The same skill and read-only server also run under LangChain and LangGraph (`agent/langgraph_review.py`; `uv run setup/check_agent.py` checks the wiring with no API key). See the [project scope](docs/SCOPE.md).

> Practice project on made-up data. Not production work.
