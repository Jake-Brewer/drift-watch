# Onboarding a firm

The model: firms **share the skills, plugin and code**. Each firm keeps its **own data, logins and settings**. The package does ship `tests/`: made-up households, and the two demo firms' test limits and expected answers (`tests/firms/`). The server never reads them; a real firm's clients and rules never go in it.

A firm installs the shared package from this repo as a plugin marketplace, the same way firms install Anthropic's financial-services plugins:

```
claude plugin marketplace add Jake-Brewer/drift-watch
claude plugin install drift-watch@drift-watch
```

A firm that improves the skill sends it back as a pull request. `uv run setup/check_shareable.py` must pass first: it fails if a shared file names a household it knows.

Each version gets a release record for a person to review, and the record is kept. A changed file needs a new version and a new review.

| When                                   | Run                                 | What it does                                                                                                                                                                                                         |
|----------------------------------------|-------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Before publishing a version            | `uv run setup/evidence.py`          | Runs the offline checks and writes `evidence/drift-watch-<version>.md`: commit, tools, rules and what backs each, check results, the sha256 of each package file the plugin loads, and blank fields for the reviewer |
| Before installing or sharing a version | `uv run setup/evidence.py --verify` | Compares the files with that record. Any changed, added or removed file fails it: re-review before sharing                                                                                                           |

| Shared (the package)                                                              | Per firm (stays with the firm)                                                                   |
|-----------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------|
| Plugin, `server.py`, `connect.py`, `firm.py`                                      | `~/.config/advisor-desk/<firm>/firm.json`: its drift limit (`limit_points`)                      |
| `firms/template.json`: a starting point for `firm.json`                           | `~/.config/advisor-desk/<firm>/`: Salesforce and Snowflake logins, key                           |
| `skills/rebalance-review/SKILL.md` (and the LangGraph agent)                      | Its Snowflake data and its Salesforce households                                                 |
| Setup SQL template, onboarding script, checks                                     | `FIRM`, the firm id, set for each advisor (step 6)                                               |
| `tests/`: the offline checks, made-up households, and the demo firms' test limits | Its audit log, `log/<firm>/calls.log`. For now this sits inside the plugin folder (see the gaps) |

## What the firm provides

| Item                       | Detail                                                                                                               |
|----------------------------|----------------------------------------------------------------------------------------------------------------------|
| A Salesforce administrator | About 10 minutes, once. Creates the app (step 2) and signs in once (step 3)                                          |
| A Snowflake administrator  | About 10 minutes, once. Runs the SQL (step 1)                                                                        |
| Households in Salesforce   | One Account per household. `AccountNumber` is the client key. `Firm__c` is set to the firm id                        |
| Positions in Snowflake     | One row per household and asset class: `CLIENT_KEY`, `ASSET_CLASS`, `MARKET_VALUE`, `TARGET_PCT` (percent, 0 to 100) |
| A firm id and a limit      | Lower-case letters, digits, `-` or `_` (for example `acme`), and the drift limit in percentage points                |

## Steps

Replace `<firm>` with the firm id.

The setup scripts (`salesforce_onboard.py` without `--check`, and `setup/snowflake_firm_b.sql`) write to Salesforce and Snowflake on purpose, run once by an administrator. They are never on the demo path.

1. **Snowflake: its own user, role, key and table.** Copy `setup/snowflake_firm_b.sql` and change `_B` and `ADVISOR_LAB_B` to the firm's names. The SQL copies the demo account's table (`LIKE ADVISOR_LAB.PUBLIC.POSITIONS`) and uses its warehouse `ADVISOR_WH`; a new firm has neither. Create the firm's own warehouse and its own positions table with the four columns above, and change every line of the SQL that names them (lines 16, 18 and 22). Make the key pair as its header says, run it as `ACCOUNTADMIN`, then write `~/.config/advisor-desk/<firm>/snowflake.json` (`account`, `user`, `key_file`, `role`, `warehouse`, `positions_table`). The role gets `SELECT` only. That is what makes Snowflake read only.
2. **Salesforce: one External Client App (by hand; Salesforce has no API for it).** Name "Advisor Desk". Callback `http://localhost:1717/callback`. Scopes `api` and `refresh_token`. Users may self-authorize. PKCE on. Copy its Consumer Key.
3. **Salesforce: the Read Only login, and the firm's limit.** Run:

   ```
   uv run setup/salesforce_onboard.py <firm> --limit <points> --login-url https://<yourfirm>.my.salesforce.com --client-id <Consumer Key> --username advisor.desk.reader@<yourfirm-domain>
   ```

   If `~/.config/advisor-desk/<firm>/firm.json` is missing, it is made from `firms/template.json` (mode 600), with `--limit` as the drift limit (default 5). An existing `firm.json` is never changed: edit it by hand to change the limit. The server will not start without it.

   It creates the `Firm__c` field, a permission set that lets the reader see it, and the reader user on the **Read Only** profile (a new user gets a one-time password, printed once). The administrator signs in once; that token is never saved. The reader then signs in once in a private window, and its refresh token is saved to `~/.config/advisor-desk/<firm>/salesforce.json` (mode 600). Run it again any time: what exists is left alone.
4. **Tag the households.** Every household Account needs `Firm__c = <firm>`. An Account with no tag is never shown to anyone.
5. **Check, with no administrator and no AI:**

   | Command                                             | What it proves                                                                                                                                                                              |
   |-----------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
   | `uv run setup/salesforce_onboard.py <firm> --check` | The login is on Read Only, it has no right to create, edit or delete Accounts, and the firm's households are visible. The check only asks Salesforce what the login may do; it never writes |
   | `uv run tests/check.py`                             | The decision code is right on made-up households at limits 2 and 5. It does not read this firm's data                                                                                       |
   | `uv run setup/check_isolation.py`                   | Each firm can read only its own table and households (needs two firms set up)                                                                                                               |
   | `uv run setup/check_agent.py`                       | The LangGraph agent sees only the firm's households. No Anthropic API, so no spend. Not offline: it signs in to the practice Salesforce and Snowflake and reads only                        |
   | `uv run setup/check_shareable.py`                   | The shared skill, plugin manifest, agent and `firms/` template name no household the repo knows                                                                                             |
6. **Tell each advisor's Claude Code the firm id.** The plugin passes `FIRM` to its server. Set it for every advisor, for example in the managed settings `env` (`"FIRM": "<firm>"`), or export it before starting Claude. Today an unset `FIRM` means firm `a` (see the gaps).
7. **Run it.** `FIRM=<firm> ./demo.sh` from a clone for Claude Code, or `FIRM=<firm> uv run agent/langgraph_review.py` for the LangGraph agent (needs `ANTHROPIC_API_KEY`; each run spends credit).

## Gaps to tell a firm about

| Gap                                | Today                                                                                                                                                                                                                   | Fix                                                                                                                                                    |
|------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| Salesforce isolation between firms | In a shared org it is code only: one login reads every firm's Accounts and the app filters by `Firm__c`. A firm with its **own** org avoids this                                                                        | One login per firm with private sharing rules, or one org per firm                                                                                     |
| Who is asking                      | One service login per firm, not one per advisor. Every advisor sees the whole firm's book                                                                                                                               | Sign in as the advisor (OAuth per user), so Salesforce shows only their own book                                                                       |
| Firm id                            | If `FIRM` is not set, the server runs as firm `a`. On a machine with both folders that is silent                                                                                                                        | No default: stop at start-up when `FIRM` is unset                                                                                                      |
| Where the audit log lives          | `log/<firm>/calls.log` is inside the plugin folder. A plugin update replaces that folder, and the old log goes with it                                                                                                  | Write it in the firm's settings folder, next to `firm.json`                                                                                            |
| Trusting the audit log             | A file the app writes; it holds the time, tool and household id only. The app could edit it                                                                                                                             | Write to a log the app cannot change                                                                                                                   |
| Answer quality                     | The log does not hold tool results, so nothing compares the final answer with the tool's numbers                                                                                                                        | Log each tool result, then check the answer's numbers against it                                                                                       |
| Target data                        | Not checked: targets add up to 100, each lies in 0 to 100, values are not negative. A class with a target but no holding is not counted as under target. Targets sit on each position row. One limit for the whole firm | DATA ERROR for each of these; targets from a per-household target table; per-model or relative limits as a table in `firm.json`, still decided in code |
| Large books                        | Only the first page of Salesforce results is read (about 2,000 households), and each `check_drift` reads the household list again                                                                                       | Follow every page; read the list once per review                                                                                                       |
| What `check_shareable.py` covers   | By default it scans `skills`, `.claude-plugin`, `agent` and `firms`, not the Python files or `tests/`. It knows only the households in this repo                                                                        | Scan every shipped file; take a firm's own client list from a file outside the repo                                                                    |
| Third-party packages               | `server.py`'s packages are not pinned, so the release record lists them but cannot hash their code                                                                                                                      | Lock them with `uv lock --script server.py` and hash the lock file                                                                                     |
| The release record                 | Made and kept in this repo, unsigned. It catches a change made after review, not tampering                                                                                                                              | Store and sign it in the firm's own registry                                                                                                           |
| Hostile prompts                    | `tests/redteam.py` has cases, but no saved run is in the repo                                                                                                                                                           | Run it, and keep a dated result with the release record                                                                                                |
| Follow-up wording                  | Planned, not built. A person approves every draft; no compliance check of the wording yet                                                                                                                               | Compliance review of the templates, then a check on each draft                                                                                         |

> Practice setup on made-up data. A real firm needs its own security and compliance review first.
