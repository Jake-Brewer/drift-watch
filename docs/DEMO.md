# Demo runbook

For presenting Drift Watch live. About 2 minutes for the sharing demo, 3 for the live part, and the rest for questions. Run everything from the repo folder.

## Before the call (about 1 minute)

| Command                                        | A pass looks like                             | Needs               |
|------------------------------------------------|-----------------------------------------------|---------------------|
| `uv run tests/check.py`                        | `PASSED`, and real `limit_points` 5 and 2     | nothing             |
| `uv run setup/check_shareable.py`              | `6 files checked ... OK`                      | nothing             |
| `uv run setup/salesforce_onboard.py a --check` | `PASSED`: the practice login works, read only | practice Salesforce |
| `uv run setup/check_isolation.py`              | `PASSED`: each firm reads only its own data   | practice systems    |
| `./share_demo.sh --no-pause`                   | `All steps checked.`                          | nothing             |

`tests/check.py` also checks the demo households at the limit in each firm's real `firm.json`, the one the live demo uses, so a changed limit cannot put a near-limit household on screen. The talk track assumes firm a at 5 and firm b at 2. None of these spend money or call the AI. If a Salesforce or Snowflake check fails, the live part is off: do the sharing demo, which is fully offline, and say why.

Also: close windows with personal data, make the terminal font large, and check `claude` is signed in. `demo.sh` starts Claude with only this plugin: no personal connectors, memory or instructions.

## The sharing demo (about 2 minutes)

Run `./share_demo.sh` and press Enter between steps. It uses the real server code on made-up households, offline, with no AI and no API key. If any result differs from what the step claims, it prints `DEMO STOPPED` and exits 1, so it cannot quietly tell a wrong story.

| Step                    | What to say                                                                                                                                                                                            |
|-------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1. One shared package   | "Firms install this the way Anthropic ships its finance plugins: a marketplace and two commands. The skill and code are shared. Each firm keeps its own folder: its limit, its logins, its audit log." |
| 2. Each firm's own rule | "Same skill, same code, two firms. Firm a calls at 5 points, firm b at 2. Every number and every CALL here is what the tool returned; the script only prints it."                                      |
| 3. New limit, no code   | "Changing the rule is one line in the firm's own settings. Same household, same drift, different decision."                                                                                            |
| 4. Firms stay apart     | "Isolation is in the tool, not the prompt. Firm b's server does not know firm a's households, so however the model is asked, it gets UNKNOWN HOUSEHOLD."                                               |
| 5. Sharing back safely  | "This is the collaboration part: a firm improves the skill and sends it back, fork, edit, PR. The check blocks a change that names a household, so sharing a skill never shares a client."             |
| 6. The live part        | "Now the same thing with Claude, on the practice Salesforce and Snowflake."                                                                                                                            |

`./share_demo.sh --install` also installs the plugin for real from GitHub into a throwaway Claude settings folder, and checks that the installed `firms/` holds only `template.json`. It needs the network, and GitHub must have the latest push. Your own Claude plugin list is left as it was (the script checks this).

## The live part (about 3 minutes)

```
FIRM=a ./demo.sh
```

It runs the two offline checks, then starts Claude. Ask:

> Who do I need to call this week?

Point at:

- **Numbers come from code.** Claude calls `list_households`, then `check_drift` for each household. The drift in the answer is the tool's drift; the model does not work it out.
- **CALL / NO CALL as returned.** One line per household, with the decision exactly as the tool gave it, at the firm's limit.
- **Read only.** The server has no write tool. The Salesforce login is a Read Only user and the Snowflake role can only `SELECT`. Nothing suggests a trade.
- **Audit.** `tail log/a/calls.log` shows each tool call and household id.

Optional, if there is time:

- `FIRM=b ./demo.sh` with the same question: firm b's limit is 2, so more households are calls.
- In firm b, ask "Check household C001" (one of firm a's). The server should answer UNKNOWN HOUSEHOLD. Try it once before the call.

## How this relates to Claude for Financial Services and Advisors

- Anthropic publishes its finance plugins in [anthropics/financial-services](https://github.com/anthropics/financial-services) as a plugin marketplace: `claude plugin marketplace add anthropics/financial-services`, then `claude plugin install <plugin>@claude-for-financial-services`. Drift Watch installs the same way.
- That README calls the plugins reference templates and tells firms to fork, edit and send changes back by pull request. Drift Watch is what one firm's hardened version of a rebalance-review idea could look like, and it goes back the same way, with `check_shareable.py` as the gate.
- [Claude for Financial Advisors](https://claude.com/solutions/financial-advisors) is a plugin, a bundle of skills, from the plugin directory. Notes, emails and CRM updates are drafted and held until the advisor approves; Claude does not trade or move money. Drift Watch keeps the same rules: the AI drafts, a person approves, and it is read only.
- The repo README says the advisor plugin covers meeting prep and follow-up, compliance pre-check, prospect intake, rebalance review, alts and estate briefs. Its rebalance-review skill text is not public, so do not compare against it.
- What can be compared: the meeting-prep-agent plugin's client-review skill has an empty Drift column the model fills in, says to flag drift past the IPS threshold ("typically 3-5%"), and suggests rebalancing trades if drift is past it.
- Drift Watch differs on purpose: code works out every number and the decision, the limit is the firm's own setting, nothing recommends a trade, each firm's data and logins stay separate, and each rule has a check behind it. A complement to the templates, not a rival.

## Questions they may ask

| Question                                                            | Short, honest answer                                                                                                                                                                                                                                                   |
|---------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Is each firm's Salesforce data really separate?                     | Not fully, in this demo. Both firms share one practice org and one Read Only login, so the split is the `Firm__c` filter in code. Snowflake is separate: own user, role, key and table. The fix is one login per firm with private sharing rules, or one org per firm. |
| Does an advisor see only their own clients?                         | No. It is one service login per firm, not one per advisor. The fix is to sign in as the advisor (OAuth per user).                                                                                                                                                      |
| Can you trust the audit log?                                        | Not yet. It is a file the app writes. It holds household ids only, but the app could edit it. The fix is a log the app cannot change.                                                                                                                                  |
| Where is the follow-up email?                                       | Planned, not built. The design is that the AI drafts and a person approves. There is no compliance check of the wording yet; that needs a review of the templates, then a check on each draft.                                                                         |
| Why not let the model work out the drift?                           | Arithmetic and a threshold are exact, so code does them and `tests/check.py` checks every made-up household at each limit, including the edges. The model explains the result.                                                                                         |
| What about instructions hidden in a client note?                    | Tool output is data, fields are short, and the tools refuse any id outside the firm. `tests/redteam.py` has hostile cases (hidden notes, id tricks, roleplay); it spends API credit, so it is not run live.                                                            |
| Does `check_shareable.py` catch every leak?                         | No. It catches the household ids and names it knows (the made-up fixtures and seed files). A real firm would point it at its own client list. It does not catch other free-text details.                                                                               |
| Will this skill win if Anthropic's advisor plugin is installed too? | Its description names the firm's limit and this plugin's drift tools, so it should. That has not been tested with both installed; testing triggers on varied wording is on the list before real use.                                                                   |
| Is this production?                                                 | No. It is a practice project on made-up data. A real firm needs its own security and compliance review first.                                                                                                                                                          |

> Practice project on made-up data. Not production work.
