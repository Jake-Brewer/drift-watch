# Drift Watch

**Which households do I need to call this week?**

A Claude Code plugin for a financial advisor. It compares each household's stock, bond and cash mix with its target. A household more than the firm's limit off target (5 percentage points by default) is a CALL. Two made-up firms share the one plugin.

Try it offline, on made-up data, with no API key. It takes a few seconds:

```
./share_demo.sh --no-pause
```

## Why a firm can trust it

| Rule                             | How it is enforced                                                                                                                                                                                                                                                                                                |
|----------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Read only                        | Three read tools and no write tool. The Snowflake role can only `SELECT` and the Salesforce login is a Read Only user, so the systems refuse writes too. Nothing recommends a trade.                                                                                                                              |
| Code does the math               | `check_drift` returns every number and the CALL / NO CALL decision. The AI reports them as returned.                                                                                                                                                                                                              |
| Each firm kept apart             | A firm's limit and logins live in its own settings folder, outside the package. The tools refuse any household id that is not the firm's own. Snowflake: a separate login per firm. Salesforce: separate in the design; in this demo the two firms share one practice login, split by a `Firm__c` filter in code. |
| The AI drafts, a person approves | Not built yet. No tool sends, saves or approves anything.                                                                                                                                                                                                                                                         |
| Audit log                        | Each tool call and household id goes to `log/<firm>/calls.log`, one file per firm. For now that folder is inside the plugin, so a plugin update replaces it ([gaps](docs/ONBOARDING.md#gaps-to-tell-a-firm-about)).                                                                                               |
| Release record                   | [`evidence/drift-watch-0.2.1.md`](evidence/drift-watch-0.2.1.md) lists the checks that ran and the sha256 of each package file the plugin loads, with blank fields for a reviewer. `uv run setup/evidence.py --verify` fails if any of those files changed after review.                                          |

## Install and share

```
claude plugin marketplace add Jake-Brewer/drift-watch
claude plugin install drift-watch@drift-watch
```

Firms share the skill, plugin and code. Each firm keeps its own data, logins and rules in its own settings folder, and each advisor's Claude Code is told the firm's id. The package does ship `tests/`: made-up households, and the two demo firms' test limits and expected answers (`tests/firms/`). The server never reads them; a real firm's clients and rules never go in it. See [onboarding a firm](docs/ONBOARDING.md). A firm that improves the skill sends it back as a pull request. `uv run setup/check_shareable.py` must pass, and a new version gets a new release record.

## What the demo shows

`./share_demo.sh` runs the real server code on made-up households. No AI is called.

- Each firm calls at its own limit.
- A new limit needs no code change.
- Firm b is refused firm a's household.
- A skill that names a client is blocked from sharing.
- A skill edited after review is caught.

If any result differs from what a step says, it prints `DEMO STOPPED` and exits 1. Leave out `--no-pause` to step through it live. The [demo runbook](docs/DEMO.md) has the talk track.

![Dana Sample Household is 11.2 points over on stocks: CALL. Lee Example Household is within 2.5 points: NO CALL](docs/img/drift.svg)

## Design decisions

| Decision                  | Chosen                                                                                                                           | Alternatives considered                                                         | Why                                                                                                                                                                                                                                 |
|---------------------------|----------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Who does the math         | Code. `check_drift` returns the drift and the decision (`server.py`).                                                            | The model works drift out from the positions; the model with a calculator tool. | Arithmetic against a limit is exact, and `tests/check.py` tests it, including households exactly at the limit.                                                                                                                      |
| What the tools may do     | Read only, three narrow tools.                                                                                                   | Write tools that check their input before writing.                              | Finding who to call needs no write, and the systems refuse writes whatever the prompt says.                                                                                                                                         |
| Where a firm's rules live | The firm's own settings folder, outside the package (`firm.py`).                                                                 | Firm files inside the package; a fork per firm.                                 | No firm installs another real firm's rules, and a new limit is one line with no code change.                                                                                                                                        |
| Logins                    | Each firm its own Snowflake user, role, key and table, and its own Read Only Salesforce user (`setup/salesforce_onboard.py`).    | One login for every firm, split in code; each advisor signs in as themselves.   | The systems, not just the code, keep firms apart. The demo's shared Salesforce login is noted above.                                                                                                                                |
| Where isolation lives     | In the tool: one function adds the firm filter, and every id is checked against the firm's own list (`connect.py`, `server.py`). | Tell the model in the prompt not to mix firms.                                  | A prompt can be talked around; code cannot.                                                                                                                                                                                         |
| Sharing safely            | `setup/check_shareable.py`, plus a release record with a sha256 for each file (`setup/evidence.py`).                             | A person reads each change; trust the git history.                              | Both run offline and give the same answer every time, and a change after review is caught.                                                                                                                                          |
| The skill                 | A firm's hardened version of a generic rebalance review.                                                                         | Use a public template as is; write a skill from scratch.                        | What the template leaves to the model (the drift, the limit, trade ideas) moved into code and the firm's settings.                                                                                                                  |
| Framework                 | An MCP server inside a Claude Code plugin.                                                                                       | An agent built for one framework.                                               | The same server and skill also run under LangGraph (`agent/langgraph_review.py`). `setup/check_agent.py` checks it with no Anthropic API, so no spend, but it is not offline: it signs in to the practice Salesforce and Snowflake. |

## Where this fits

Anthropic shares its finance plugins as a marketplace, [anthropics/financial-services](https://github.com/anthropics/financial-services). Its README calls them reference templates: a firm forks one, edits it and sends changes back by pull request. It lists an advisor plugin that covers meeting prep and follow-up, compliance pre-check, prospect intake, rebalance review, and briefs on alternative investments and estates. [Claude for Financial Advisors](https://claude.com/solutions/financial-advisors) holds notes, emails and CRM updates until the advisor approves, and does not trade or move money.

Drift Watch is one firm's hardened version of the rebalance-review idea, not a rival to it. For example, the meeting-prep-agent plugin's client-review skill has the model fill in a Drift column and flag drift past the investment policy statement's limit ("typically 3-5%"). Here, code works out every number and decision, the limit is the firm's own setting, and nothing recommends a trade.

## Status

Working: three read-only tools, the skill, per-firm limits and logins, the sharing checks and the release record. `client_context` (relationship notes) is optional and off the live demo path: its Salesforce fields are not created in the practice org, so live it returns NO CONTEXT, and `demo.sh` switches it off. Not built yet: follow-up drafts with approval, per-advisor sign-in, and an audit log kept outside the plugin folder. `tests/redteam.py` holds hostile-prompt cases (hidden notes, id tricks, roleplay); it spends API credit, and no saved run is in the repo yet. See the [project scope](docs/SCOPE.md) and the [gaps](docs/ONBOARDING.md#gaps-to-tell-a-firm-about).

> Practice project on made-up data. Not production work.
