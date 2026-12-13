# Onboarding a firm

The model: companies **share the skills, plugin and code**. Each company keeps its **own data, logins, settings and audit log**. Nothing a firm owns is in the shared package, and nothing in the shared package holds a firm's data.

A firm installs the shared package from this repo as a plugin marketplace, the same way firms install Anthropic's financial-services plugins:

```
claude plugin marketplace add Jake-Brewer/drift-watch
claude plugin install drift-watch@drift-watch
```

A firm that improves the skill sends it back as a pull request. `uv run setup/check_shareable.py` must pass first: it fails if any shared file names a household.

| Shared (the package)                                          | Per firm (stays with the firm)                                              |
|---------------------------------------------------------------|-----------------------------------------------------------------------------|
| Plugin, `server.py`, `connect.py`, `firm.py`                  | `~/.config/advisor-desk/<firm>/firm.json`: its drift limit (`limit_points`) |
| `firms/template.json`: a starting point for `firm.json`       | `~/.config/advisor-desk/<firm>/`: Salesforce and Snowflake logins, key      |
| `skills/rebalance-review/SKILL.md` (and the LangGraph agent)  | Its Snowflake data and its Salesforce households                            |
| Setup SQL template, onboarding script, checks                 | `log/<firm>/calls.log`: its audit log                                       |
| Offline decision check `tests/check.py` and its made-up firms |                                                                             |

## What the firm provides

| Item                       | Detail                                                                                           |
|----------------------------|--------------------------------------------------------------------------------------------------|
| A Salesforce administrator | About 10 minutes, once. Creates the app (step 2) and signs in once (step 3)                      |
| A Snowflake administrator  | About 10 minutes, once. Runs the SQL (step 1)                                                    |
| Households in Salesforce   | One Account per household. `AccountNumber` is the client key. `Firm__c` is set to the firm id    |
| Positions in Snowflake     | One row per household and asset class: `CLIENT_KEY`, `ASSET_CLASS`, `MARKET_VALUE`, `TARGET_PCT` |
| A firm id and a limit      | Lower-case letters, digits, `-` or `_` (for example `acme`), and the drift limit in points       |

## Steps

Replace `<firm>` with the firm id.

1. **Snowflake: its own user, role, key and table.** Copy `setup/snowflake_firm_b.sql`, change `_B` and `ADVISOR_LAB_B` to the firm's names, make the key pair as its header says, run it as `ACCOUNTADMIN`, then write `~/.config/advisor-desk/<firm>/snowflake.json` (`account`, `user`, `key_file`, `role`, `warehouse`, `positions_table`). The role gets `SELECT` only. That is what makes Snowflake read only.
2. **Salesforce: one External Client App (by hand; Salesforce has no API for it).** Name "Advisor Desk". Callback `http://localhost:1717/callback`. Scopes `api` and `refresh_token`. Users may self-authorize. PKCE on. Copy its Consumer Key.
3. **Salesforce: the Read Only login, and the firm's limit.** Run:

   ```
   uv run setup/salesforce_onboard.py <firm> --limit <points> --login-url https://<yourfirm>.my.salesforce.com --client-id <Consumer Key> --username advisor.desk.reader@<yourfirm-domain>
   ```

   If `~/.config/advisor-desk/<firm>/firm.json` is missing, it is made from `firms/template.json` (mode 600), with `--limit` as the drift limit (default 5). An existing `firm.json` is never changed: edit it by hand to change the limit. The server will not start without it.

   It creates the `Firm__c` field, a permission set that lets the reader see it, and the reader user on the **Read Only** profile (a new user gets a one-time password, printed once). The administrator signs in once; that token is never saved. The reader then signs in once in a private window, and its refresh token is saved to `~/.config/advisor-desk/<firm>/salesforce.json` (mode 600). Run it again any time: what exists is left alone.
4. **Tag the households.** Every household Account needs `Firm__c = <firm>`. An Account with no tag is never shown to anyone.
5. **Check, with no administrator and no AI:**

   | Command                                             | What it proves                                                                                                              |
   |-----------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
   | `uv run setup/salesforce_onboard.py <firm> --check` | The login is on Read Only, Salesforce refuses a create, the firm's households are visible                                   |
   | `uv run tests/check.py`                             | The decision code is right on made-up households at limits 2 and 5. It does not check at this firm's limit or read its data |
   | `uv run setup/check_isolation.py`                   | Each firm can read only its own table and households (needs two firms set up)                                               |
   | `uv run setup/check_agent.py`                       | The LangChain agent sees only the firm's households (no API key, no spend)                                                  |
   | `uv run setup/check_shareable.py`                   | The shared skill, plugin, agent and `firms/` template name no household, so sharing them shares no client                   |
6. **Run it.** `FIRM=<firm> ./demo.sh` for Claude Code, or `FIRM=<firm> uv run agent/langgraph_review.py` for the LangGraph agent (needs `ANTHROPIC_API_KEY`; each run spends credit).

## Gaps to tell a firm about

| Gap                                | Today                                                                                                                                            | Fix                                                                |
|------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| Salesforce isolation between firms | In a shared org it is code only: one login reads every firm's Accounts and the app filters by `Firm__c`. A firm with its **own** org avoids this | One login per firm with private sharing rules, or one org per firm |
| Who is asking                      | One service login per firm, not one per advisor, so Salesforce cannot show an advisor only their own book                                        | Sign in as the advisor (OAuth per user)                            |
| The audit log                      | A file the app writes; it holds household ids only. The app could edit it                                                                        | Write to a log the app cannot change                               |
| Follow-up wording                  | Planned, not built. A person approves every draft; no compliance check of the wording yet                                                        | Compliance review of the templates, then a check on each draft     |

> Practice setup on made-up data. A real firm needs its own security and compliance review first.
