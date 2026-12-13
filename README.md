# Drift Watch

**Which households do I need to call this week?**

A Claude Code plugin for a financial advisor. It compares each household's stock, bond and cash mix with its target, and says who to call.

## What it will answer

![Dana Sample Household is 11.2 points over on stocks: CALL. Lee Example Household is within 2.5 points: NO CALL](docs/img/drift.svg)

## How it works

![The advisor asks, a skill guides Claude, and narrow tools read Salesforce and Snowflake. A draft follow-up with human approval is planned.](docs/img/flow.svg)

- **Code does the math.** The AI explains the numbers and never works them out.
- **Read only.** No tool can trade or change a record.
- **One settings file per firm.** Each firm's limit is in `firm.json` in its own settings folder, beside its sign-in files, not in the shared package. A different limit needs no code change, and no firm gets another's rules. Each firm also has its own audit log and Snowflake login (user, role, key and table); in this demo the two firms still share one Salesforce login, which is a Read Only user so Salesforce itself refuses writes.

## Where this fits

Anthropic shares its finance plugins as a marketplace, [anthropics/financial-services](https://github.com/anthropics/financial-services). Its README calls them reference templates: a firm forks one, edits it and sends changes back by pull request. The README describes an advisor plugin covering meeting prep and follow-up, compliance pre-check, prospect intake, rebalance review, alts and estate briefs. [Claude for Financial Advisors](https://claude.com/solutions/financial-advisors) holds its drafts until the advisor approves, and does not trade or move money.

Drift Watch is one firm's hardened version of that rebalance-review idea, not a rival to it. Anthropic's meeting-prep-agent plugin, for example, has the model fill in a Drift column and flag drift past the IPS threshold ("typically 3-5%"). Here, on purpose:

- code works out every number and the CALL / NO CALL decision;
- the limit is the firm's own setting;
- nothing recommends a trade;
- each firm's data and logins stay separate, and each rule has a check behind it.

## Install

```
claude plugin marketplace add Jake-Brewer/drift-watch
claude plugin install drift-watch@drift-watch
```

Firms share the skill and plugin; each keeps its own data and logins. See [onboarding a firm](docs/ONBOARDING.md).

## Status

In development. Working now: three read-only tools, the skill, per-firm limits and an audit log. An offline check of the decisions (`uv run tests/check.py`) runs before the demo starts. Next: a follow-up draft with human approval. The same skill and read-only server also run under LangChain and LangGraph (`agent/langgraph_review.py`; `uv run setup/check_agent.py` checks the wiring with no API key). See the [project scope](docs/SCOPE.md), and the [demo runbook](docs/DEMO.md) (`./share_demo.sh` shows the sharing story offline in about two minutes).

> Practice project on made-up data. Not production work.
