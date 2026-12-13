# Drift Watch: project scope

Version 0.1 · 2026-12-11

|             |                                                                                  |
|-------------|----------------------------------------------------------------------------------|
| **Problem** | An advisor can't quickly see which households have drifted from their target mix |
| **Goal**    | Answer "Which households do I need to call this week?" and prepare a follow-up   |
| **User**    | A financial advisor                                                              |
| **Form**    | A reusable Claude Code plugin, with one settings file per firm                   |

## How it works

![Data flow from the advisor through the skill and tool server to Salesforce, Snowflake, the firm's own firm.json and the audit log](img/flow.svg)

## The decision

A household gets a **CALL** when any asset class is more than the firm's limit off target. Shown with a limit of 5 points.

![Dana Sample Household is 11.2 points over on stocks: CALL. Lee Example Household is within 2.5 points: NO CALL](img/drift.svg)

## Scope

| In scope                                | Out of scope                       |
|-----------------------------------------|------------------------------------|
| Made-up households for two firms        | Trading or rebalancing             |
| Read from Salesforce and Snowflake      | Investment advice                  |
| Drift calculated in code                | Writing to Salesforce or Snowflake |
| A skill with the firm's steps           | Contacting clients                 |
| A second firm with a different limit    | Real client data                   |
| A draft follow-up, approved by a person | Per-advisor sign-in                |
| Audit log and checks                    | Hosting or production release      |

## Rules, and what enforces each

| Rule                                              | Enforced by                                                                                                                                                                                                                      |
|---------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Never share one client's information with another | Each firm's server lists only its own households (the `Firm__c` tag, filtered in one function) and uses its own Snowflake login; the skill forbids mixing households. A check that reads a draft for other households is planned |
| The AI drafts, a person approves                  | Not built: there are no drafts yet, and no approval step in code. The plan is that a person reads each draft and approves it; the AI has no approve or send tool                                                                 |
| Read only                                         | No write tools; the Snowflake role and the Salesforce Read Only user can only read                                                                                                                                               |
| Code does the math                                | The tool returns the numbers and the decision                                                                                                                                                                                    |

## Done when

- [x] At a limit of 5, Dana is CALL and Lee is NO CALL
- [x] At a limit of 2, both are CALL, with no code change
- [ ] A draft exists only after a request, and only a person can approve it
- [x] Every tool call appears in the log
- [x] The checks pass for both firms (`uv run tests/check.py`, also run by `demo.sh`)

## Build order

![Six build steps; the demo works after step 2](img/build.svg)

## Needed before real use

- Each advisor signs in as themselves and sees only their own households
- Each firm's Salesforce data kept apart by the org itself, not only by the code. In this demo both firms share one Salesforce org and login. Snowflake is already separate: firm b has its own user, role, key and table, and a household id the firm's Salesforce does not list is refused
- Approval in its own screen, with a record of who approved what
- A log the app cannot edit
- Tests that the skill triggers on varied wording
- Compliance review of what a follow-up may say

---

*Practice project on made-up data. Not production work.*
