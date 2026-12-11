# Drift Watch

**Which households do I need to call this week?**

A Claude Code plugin for a financial advisor. It compares each household's stock, bond and cash mix with its target, says who to call, and drafts a follow-up that a person approves.

## What it will answer

![Dana Sample Household is 11.2 points over on stocks: CALL. Lee Example Household is within 2.5 points: NO CALL](docs/img/drift.svg)

## How it works

![The advisor asks, a skill guides Claude, narrow tools read Salesforce and Snowflake, and a person approves the draft](docs/img/flow.svg)

- **Code does the math.** The AI explains the numbers and never works them out.
- **Read only.** No tool can trade or change a record.
- **A person approves.** The AI can draft a follow-up, but cannot approve it.
- **One settings file per firm.** A different limit needs no code change.

## Status

In development. Working now: two read-only tools, the skill, per-firm limits and an audit log. Next: a follow-up draft with human approval, and automated checks. See the project scope."

> Practice project on made-up data. Not production work.
