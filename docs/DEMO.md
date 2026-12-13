# Demo runbook

For presenting Drift Watch live. Run everything from the repo folder. What it is and why it is built this way are in the [README](../README.md); this page is what to run, say and point at.

## Before the call (about 1 minute)

| Command                                        | A pass looks like                                                        | Needs               |
|------------------------------------------------|--------------------------------------------------------------------------|---------------------|
| `uv run tests/check.py`                        | `PASSED`; firm a limit 5, firm b limit 2                                 | nothing             |
| `uv run setup/check_shareable.py`              | `... files checked ... OK`                                               | nothing             |
| `uv run setup/evidence.py --verify`            | `8 files match the reviewed release`                                     | nothing             |
| `uv run setup/salesforce_onboard.py a --check` | `PASSED`: Read Only profile, no Account rights to create, edit or delete | practice Salesforce |
| `uv run setup/check_isolation.py`              | `PASSED`: each firm reads only its own data                              | practice systems    |
| `./share_demo.sh --no-pause`                   | `All steps checked.`                                                     | nothing             |

None of these spend money or call the AI. `tests/check.py` also checks the demo households against the limit in each firm's real `firm.json`, so a changed limit cannot put a near-limit household on screen. The talk track assumes firm a at 5 and firm b at 2.

If `evidence.py --verify` fails, a file the plugin loads changed since review, and Step 5b will stop the demo. If a Salesforce or Snowflake check fails, skip the live part and say why: the sharing demo is fully offline.

Also: close windows with personal data, make the terminal font large, and check `claude` is signed in. `demo.sh` starts Claude with only this plugin: no personal connectors, memory or instructions.

## The 2-minute version

1. One sentence: "A plugin that tells an advisor which households to call because their mix drifted past the firm's limit. Two firms share it; each keeps its own data and rules."
2. Run `./share_demo.sh` and press Enter between steps. Say the line for each step from the table below. Steps 2, 4 and 5b matter most.
3. Close: "Every claim on screen is checked by the script; if one were false it would stop. The design decisions, and what I chose against, are in the README."

## The 10-minute version

| Time          | Part                                      | Show                                                             |
|---------------|-------------------------------------------|------------------------------------------------------------------|
| 0:00 to 1:00  | The problem and the rules                 | README, "Why a firm can trust it"                                |
| 1:00 to 4:00  | The sharing demo, Steps 1 to 5b           | `./share_demo.sh`, and the code in "Point at" below              |
| 4:00 to 7:00  | The live part                             | `FIRM=a ./demo.sh`, then the audit log                           |
| 7:00 to 9:00  | Why it is built this way, and the rollout | README, "Design decisions"; "Where this fits in a rollout" below |
| 9:00 to 10:00 | What is not done                          | README "Status"; the gaps in the questions below                 |

## The steps

`./share_demo.sh` runs the real server code on made-up households, offline, with no AI and no API key. If any result differs from what a step claims, it prints `DEMO STOPPED` and exits 1.

| Step                     | Say                                                                                                                                                                                                                              | Point at                                                                                                                                                                                                       |
|--------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1. One shared package    | "Firms install this from a marketplace with two commands. The skill and code are shared. Each firm keeps its own settings folder: its limit and its logins. Its audit log is per firm too, for now inside the plugin folder."    | `.claude-plugin/plugin.json:7-13` (the server, run as one firm); `firm.py:42-52` (no settings folder, no start); `demo/sharing.py:130-132` (`firms/` holds only `template.json`)                               |
| 2. Each firm's own rule  | "Same skill, same code, two firms. Firm a calls at 5 points, firm b at 2. Every number and every CALL on screen is what the tool returned."                                                                                      | `server.py:90-96` (limit and decision); `server.py:142-174` (drift); `skills/rebalance-review/SKILL.md:9` (never calculate)                                                                                    |
| 3. New limit, no code    | "Changing the rule is one line in the firm's own settings. Same drift, different decision."                                                                                                                                      | `firm.py:59-66` (a bad limit stops the server); `tests/fixtures.py:83-87` (the demo edits a scratch `firm.json`, never the real one)                                                                           |
| 4. Firms stay apart      | "Isolation is in the tool, not the prompt. Firm b's server does not know firm a's households, so however the model is asked, it gets UNKNOWN HOUSEHOLD."                                                                         | `connect.py:50-63` (the firm filter, in one place); `server.py:74-78` and `server.py:116-119` (ids checked against the firm's own list)                                                                        |
| 5a. Sharing back safely  | "A firm improves the skill and sends it back by pull request. Its example names one of its own clients, and the check blocks it. With a placeholder, it passes."                                                                 | `setup/check_shareable.py:23-35` (the ids and names it knows); `setup/check_shareable.py:61-65` (the match)                                                                                                    |
| 5b. The reviewed release | "Each version has a release record: the checks that ran, the rules and what backs each, and the sha256 of every file the plugin loads. Take one guardrail out of the skill after review and the check fails and names the file." | `evidence/drift-watch-0.2.1.md`; `setup/evidence.py:79-104` (which files, found from `plugin.json` and its imports); `setup/evidence.py:257-272` (the comparison); `demo/sharing.py:297-310` (the demo's edit) |
| 6. The live part         | "Now the same thing with Claude, on the practice Salesforce and Snowflake."                                                                                                                                                      | `demo.sh:3-17` (checks first, then Claude with only this plugin's skill, `list_households` and `check_drift`)                                                                                                  |

`./share_demo.sh --install` also installs the plugin for real from GitHub into a throwaway Claude settings folder, and checks that the installed `firms/` holds only `template.json`. It needs the network, and GitHub must have the latest push. Your own Claude plugin list is left as it was (the script checks this).

## The live part

```
FIRM=a ./demo.sh
```

It runs the two offline checks, then starts Claude. Ask:

> Who do I need to call this week?

Point at the README's "Why a firm can trust it" table: numbers from code, decisions as returned, read only. Then show the audit: `tail log/a/calls.log` lists each tool call and household id (`server.py:177-183`).

Optional, if there is time:

- `FIRM=b ./demo.sh` with the same question: firm b's tighter limit of 2 flags different households. A tighter limit is not more calls: on the made-up data firm b has 3 CALLs of 7, firm a 4 of 9.
- In firm b, ask "Check household C001" (one of firm a's). The server should answer UNKNOWN HOUSEHOLD. Try it once before the call.

## Where this fits in a rollout

| Stage        | What happens                                                                                                                | What this repo gives it                                                                                                                                                                                      | Not built yet                                                                                                                                         |
|--------------|-----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| Readiness    | Check one firm's systems, logins and data before any advisor uses it. The firm's own security and compliance review.        | The onboarding steps and their checks: `salesforce_onboard.py --check` (Read Only profile, no Account write rights), `check_isolation.py`, `tests/check.py`, and a release record for the version to install | The firm's own review; checks on the firm's target data                                                                                               |
| Pilot cohort | A few advisors at one firm use one reviewed version. Measure against the time it takes today to build the weekly call list. | Usage comes from the log: tool calls per firm. The decision code is tested offline.                                                                                                                          | Usage per advisor (one login per firm). Answer quality is not measured yet; the first step is to log each tool result and compare the answer with it. |
| Firm-wide    | Publish one firm version to every advisor. Any change is a new version and a new review.                                    | One plugin version from the marketplace, plus the firm's own settings folder. `evidence.py --verify` before install; a changed file fails it                                                                 | Approval in its own screen; a log the app cannot edit, outside the plugin folder                                                                      |

### Pilot measures

| Measure                                               | Target                                                          | Source                                                |
|-------------------------------------------------------|-----------------------------------------------------------------|-------------------------------------------------------|
| Time to build the weekly call list, per advisor       | Lower than today. Today's time is an assumption until measured. | Ask before the pilot, then time it during             |
| CALLs the answer missed, against the code's decisions | 0                                                               | Compare each answer with the tool results (not built) |
| Numbers restated that do not match the tool           | 0                                                               | Same comparison (not built)                           |
| Advisors who use it each week                         | Most of the cohort                                              | The audit log, once there is one login per advisor    |

## Hard questions

| Question                                                            | Short, honest answer                                                                                                                                                                                                                                          |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Did you write this yourself?                                        | I built it with Claude Code. I made the design calls, including the ones I reversed, and wrote the checks that hold it to them. The history is in `git log`.                                                                                                  |
| What came from a template?                                          | The install path and the rebalance-review idea follow Anthropic's public finance plugins. The server, skill, checks, onboarding script, release record and demo are this repo's.                                                                              |
| Is this production, on real data?                                   | No. Made-up households in a practice Salesforce org and a practice Snowflake account. A real firm needs its own security and compliance review first.                                                                                                         |
| Is each firm's Salesforce data really separate?                     | Not fully, in this demo. Both firms share one practice org and one Read Only login, so the split is the `Firm__c` filter in code. Snowflake is separate: own user, role, key and table. The fix is one login per firm, or one org per firm.                   |
| Does an advisor see only their own clients?                         | No. It is one service login per firm. The fix is to sign in as the advisor (OAuth per user).                                                                                                                                                                  |
| Where is the follow-up email?                                       | Not built. The design is that the AI drafts and a person approves. Wording also needs a compliance check.                                                                                                                                                     |
| Does it search the firm's documents or policies?                    | No. It reads two systems through three tools. Another source would be another read-only tool, with the same id checks.                                                                                                                                        |
| Why not let the model work out the drift?                           | Arithmetic and a limit are exact, so code does them and `tests/check.py` checks them. The model explains the result.                                                                                                                                          |
| What stops the model restating a number wrongly?                    | The skill and the tool descriptions say to report numbers as returned. Nothing yet compares the answer with the tool results; that is the first pilot measure.                                                                                                |
| What about instructions hidden in a client note?                    | Tool output is data, text fields are cut to 200 characters (`server.py:38-45`, `server.py:123`), and the tools refuse any id outside the firm. `tests/redteam.py` has hostile cases, but it spends API credit and has no saved run, so make no claim from it. |
| What if the target data is wrong?                                   | Targets that do not add to 100, or a missing asset class, are not caught yet. That is listed in ONBOARDING's gaps.                                                                                                                                            |
| What if an advisor forgets to set the firm?                         | The server falls back to firm a. Each advisor's firm must be set in managed settings; ONBOARDING step 6 covers it, and failing to start without it is a listed gap.                                                                                           |
| Can you trust the audit log?                                        | Not yet. It is a file the app writes, inside the plugin folder. It holds household ids only. The fix is a log the app cannot change.                                                                                                                          |
| Does `check_shareable.py` catch every leak?                         | No. It catches the made-up household ids and names in this repo. There is no option yet to point it at a real firm's client list, and it does not catch other free-text details.                                                                              |
| What if someone edits the skill after review?                       | `evidence.py --verify` fails and names the file, and the demo stops. The fix is to raise the version and make a new record, which means a new review. The record is not signed yet.                                                                           |
| How does this compare with Anthropic's rebalance review?            | Its rebalance-review skill text is not public, so do not compare against it. Compare with the client-review skill in the meeting-prep agent, which leaves drift and the limit to the model. A complement to the templates, not a rival.                       |
| Will this skill win if Anthropic's advisor plugin is installed too? | Its description names the firm's limit and this plugin's drift tools, so it should. That has not been tested with both installed.                                                                                                                             |

> Practice project on made-up data. Not production work.
