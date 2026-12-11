# /// script
# dependencies = ["snowflake-connector-python"]
# ///
"""Live check that each firm's Snowflake login reads only its own positions table.

For every firm folder under ~/.config/advisor-desk (or ADVISOR_CONFIG_DIR), sign in
with that firm's own snowflake.json and try to read every firm's positions table.
Reading its own must work; reading another firm's must be refused. This only runs
SELECT COUNT(*), and it needs the real sign-in files, so it is not part of tests/.

Salesforce is not checked: the demo's firms share one login there.

Run with: uv run setup/check_isolation.py
Exit status 1 means a firm could read another firm's table, or could not read its own.
"""

import json
import os
import sys
import warnings
from pathlib import Path

import snowflake.connector

warnings.filterwarnings("ignore")

SETTINGS_ROOT = Path(os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk")

settings = {
    folder.name: json.loads((folder / "snowflake.json").read_text())
    for folder in sorted(SETTINGS_ROOT.iterdir())
    if (folder / "snowflake.json").is_file()
}

problems = []
for firm, own in settings.items():
    with snowflake.connector.connect(
        account=own["account"],
        user=own["user"],
        private_key_file=own["key_file"],
        role=own["role"],
        warehouse=own["warehouse"],
    ) as connection:
        for table_owner, other in settings.items():
            table = other["positions_table"]
            if table_owner != firm and table == own["positions_table"]:
                problems.append(f"firms {firm} and {table_owner} share the table {table}")
                continue
            try:
                connection.cursor().execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                readable = True
            except snowflake.connector.errors.ProgrammingError:
                readable = False
            should_read = table_owner == firm
            verdict = "ok" if readable == should_read else "WRONG"
            if verdict == "WRONG":
                problems.append(f"firm {firm} {'cannot read its own' if should_read else 'can read'} {table}")
            print(f"{verdict:5} firm {firm} ({own['user']}) {'reads' if readable else 'refused'} {table}")

print("FAILED" if problems else "PASSED")
for problem in problems:
    print(" -", problem)
sys.exit(1 if problems else 0)
