# Release record: drift-watch 0.2.1

Made by `uv run setup/evidence.py` for a person to review. Check that the files still
match with `uv run setup/evidence.py --verify`.

- Plugin: drift-watch
- Version: 0.2.1
- Date: 2026-12-13
- Built from commit: 4ab499f523b5719f2c088d85b1b7dd943bd0bd2b (plus uncommitted changes to these files)

## Review (a person fills this in)

| Field         | Value |
|---------------|-------|
| Reviewer      |       |
| Decision      |       |
| Conditions    |       |
| Date approved |       |

## What it can touch

The tools the AI may call, from server.py:

- `list_households`: List every household's id and name.
- `check_drift`: Check whether one household has drifted far enough from target to call.
- `client_context`: Get the relationship notes for one household, to prepare a call.

## Rules, and what backs each

| Rule                                               | Backed by                                                                                                                                                                                                                             |
|----------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Read only                                          | server.py has no write tool (the tools above). Login rights are checked live, per firm, by `setup/salesforce_onboard.py <firm> --check`; the Snowflake role is granted SELECT only by `setup/snowflake_firm_b.sql`. Neither runs here |
| Code does the math                                 | `tests/check.py` (below): each decision and drift on made-up households                                                                                                                                                               |
| Each firm sees only its own households             | `tests/check.py` (below): another firm's id gets UNKNOWN HOUSEHOLD. Live: `setup/check_isolation.py`, not run here. The two demo firms share one practice Salesforce login, so there the split is the Firm__c filter in code          |
| Shared files name no household                     | `setup/check_shareable.py` (below), against the made-up households the repo knows                                                                                                                                                     |
| A firm's rules and logins stay outside the package | firm.py reads them from the firm's settings folder; `firms/` holds only template.json (the file list below)                                                                                                                           |
| The AI drafts; a person approves                   | Not built: there is no draft feature yet                                                                                                                                                                                              |
| Audit log per firm                                 | server.py writes `log/<firm>/calls.log` inside the plugin folder, which a plugin update replaces. Not yet kept in the firm's settings folder                                                                                          |

## Checks run (offline)

| Check                             | Exit | Last line of output                                    |
|-----------------------------------|------|--------------------------------------------------------|
| `uv run tests/check.py`           | 0    | PASSED                                                 |
| `uv run setup/check_shareable.py` | 0    | 6 files checked against 70 household ids and names: OK |
| `claude plugin validate .`        | 0    | ✔ Validation passed with warnings                      |

Warnings:

- `claude plugin validate .`: description: No marketplace description provided. Adding a description helps users understand what this marketplace offers
- `claude plugin validate .`: root: CLAUDE.md at the plugin root is not loaded as project context. To ship context with your plugin, use a skill (skills/<name>/SKILL.md) instead.

## Package files the plugin loads (sha256)

A change to any of these files needs a new review. `sha256sum -c` can check them too.
The hashes catch a change made after review. They do not stop tampering, because this
record sits in the same repo; a firm keeps its own signed copy in its registry.

```
ba325e11bf94ee5f9d39eb44d36d56692b9bc81e3bba7defaf67ca2cbeb6bce7  .claude-plugin/icon.png
ef11bd47d207f4a4cf828151f0ac8d517fc8bfa265c76be1e74f739fb4eb9ecf  .claude-plugin/marketplace.json
9ee7efbfa0d017fc7a7dd2f549fca4a077e3cc0802d48ce19272c7d09504395d  .claude-plugin/plugin.json
d27b4af2297f3b680314bce114aa629cf80546f32ec6df4426273c68233c10f3  connect.py
7aa1d24689b44333d5674890b838f5e8480a682c5d4e27dec2d6e02e430f6380  firm.py
07ba43920d68a71de93f9a33462ebafbf5d1734daa61e3e672776a67d76fa3b2  firms/template.json
a6933167fd8e28efc21f81709b25038cac1eeed8cab2cbb06799c9c58e716c00  server.py
0f92a018ea4bdba8571a5d24b3df483010a83a4b8901e9351edf55c2a7032bb4  skills/rebalance-review/SKILL.md
```

## Third-party packages (not pinned)

server.py asks uv for these. Their versions are not locked, so their code is not
covered by the hashes above.

- `mcp>=1.27,<2`
- `httpx`
- `snowflake-connector-python`
