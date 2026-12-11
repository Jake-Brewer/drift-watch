"""Write load files for the made-up households in households.json.

Nothing is loaded for you: Drift Watch only reads Salesforce and Snowflake. This
makes two files in seed/ for a person to load with their own write access:

    seed/<table>.sql               DELETE then INSERT for each household's positions
    seed/salesforce_accounts.csv   Name, AccountNumber, for Salesforce's Data Import Wizard

Each firm has its own Snowflake table, so run this once per table; each run writes its
own .sql file. Both firms share one Salesforce org, so the CSV is imported only once.

and prints the "expect" lines to put in firms/*.json once they are loaded.

Run with: python3 tests/make_seed.py [DATABASE.SCHEMA.TABLE]
"""

import csv
import json
import re
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TABLE = sys.argv[1] if len(sys.argv) > 1 else "ADVISOR_LAB.PUBLIC.POSITIONS"
if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*(\.[A-Za-z_][A-Za-z0-9_$]*){0,2}", TABLE):
    raise SystemExit(f"Not a table name: {TABLE!r}")

households = json.loads((REPO_DIR / "tests" / "households.json").read_text())
# Households marked "live" are already loaded; they are listed only for the expect lines.
to_load = [h for h in households if not h.get("live")]
seed_dir = REPO_DIR / "seed"
seed_dir.mkdir(exist_ok=True)

ids = ", ".join(f"'{h['id']}'" for h in to_load)
lines = [
    f"-- Made-up households for {TABLE}. Run once as a role that can write to it, not the",
    "-- read-only service role. The DELETE comes first, so a rerun does not double the rows.",
    f"DELETE FROM {TABLE} WHERE CLIENT_KEY IN ({ids});",
]
for household in to_load:
    for asset_class, value, target in household["positions"]:
        lines.append(
            f"INSERT INTO {TABLE} (CLIENT_KEY, ASSET_CLASS, MARKET_VALUE, TARGET_PCT) "
            f"VALUES ('{household['id']}', '{asset_class}', {value}, {target});"
        )
sql_file = seed_dir / f"{TABLE.replace('.', '_')}.sql"
sql_file.write_text("\n".join(lines) + "\n")

with open(seed_dir / "salesforce_accounts.csv", "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Name", "AccountNumber"])
    for household in to_load:
        writer.writerow([household["name"], household["id"]])

print(f"Wrote {sql_file} and {seed_dir / 'salesforce_accounts.csv'}\n")
print('After loading, add these to the "expect" of each firm file:')
for firm_file in sorted((REPO_DIR / "firms").glob("*.json")):
    limit = json.loads(firm_file.read_text())["limit_points"]
    wanted = {h["id"]: h["expect"]["decision"][str(limit)] for h in households}
    print(f"  {firm_file.name} (limit {limit}): {json.dumps(wanted)}")
