# /// script
# dependencies = ["snowflake-connector-python"]
# ///
"""Live check that each firm's Snowflake login reads only its own positions table.

For every firm folder under ~/.config/advisor-desk (or ADVISOR_CONFIG_DIR), sign in
with that firm's own snowflake.json and try to read every firm's positions table.
Reading its own must work; reading another firm's must be refused. This only runs
SELECT COUNT(*), and it needs the real sign-in files, so it is not part of tests/.

Salesforce is checked too, but differently: the firms share one login there, so isolation
is the Firm__c tag plus the filter in connect.query_accounts. Each firm, run in its own
process, must list at least one household and none that another firm lists.

Run with: uv run setup/check_isolation.py
Exit status 1 means a firm could read another firm's table, or could not read its own.
"""

import argparse
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

import snowflake.connector

warnings.filterwarnings("ignore")

argparse.ArgumentParser(
    description=__doc__.split("\n\n")[0]
).parse_args()  # so --help only prints help

SETTINGS_ROOT = Path(
    os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk"
)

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
                problems.append(
                    f"firm {firm} {'cannot read its own' if should_read else 'can read'} {table}"
                )
            print(
                f"{verdict:5} firm {firm} ({own['user']}) "
                f"{'reads' if readable else 'refused'} {table}"
            )

LIST_HOUSEHOLDS = (
    "import connect, json; "
    "print(json.dumps([r['AccountNumber'] "
    "for r in connect.query_accounts('AccountNumber', 'Name')]))"
)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
listed = {}
for firm in settings:
    run = subprocess.run(
        [
            "uv",
            "run",
            "--with",
            "httpx",
            "--with",
            "snowflake-connector-python",
            "python",
            "-c",
            LIST_HOUSEHOLDS,
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        env={**os.environ, "FIRM": firm},
    )
    if run.returncode != 0:
        problems.append(
            f"firm {firm} could not list Salesforce households: {run.stderr.strip()[-200:]}"
        )
        continue
    listed[firm] = set(json.loads(run.stdout.strip().splitlines()[-1]))
    print(
        f"{'ok' if listed[firm] else 'WRONG':5} firm {firm} "
        f"sees {len(listed[firm])} Salesforce households"
    )
    if not listed[firm]:
        problems.append(f"firm {firm} sees no Salesforce households")
for firm, ids in listed.items():
    for other, other_ids in listed.items():
        if firm < other and ids & other_ids:
            problems.append(
                f"firms {firm} and {other} both see Salesforce households {sorted(ids & other_ids)}"
            )

print("FAILED" if problems else "PASSED")
for problem in problems:
    print(" -", problem)
sys.exit(1 if problems else 0)
