"""Write load files for the made-up households in households.json.

Nothing is loaded for you: Drift Watch only reads Salesforce and Snowflake. This
makes files in seed/ for a person to load with their own write access:

    seed/<table>.sql               one per firm: DELETE then INSERT of that firm's positions
    seed/salesforce_accounts.csv   Name, AccountNumber, Firm__c, for Salesforce's Data Import Wizard

Edge cases marked "offline" in households.json are never written here.

Each firm has its own Snowflake table, so each .sql file holds only that firm's
households. Its DELETE also covers the other firms' ids, which clears out any
stale copy of another firm's rows, and it comes first, so a rerun does not double
the rows. Run the .sql files as a role that can write, not the read-only service
role. Both firms share one Salesforce org, so the CSV is imported once; Firm__c
says which firm each account belongs to.

It also prints the "expect" lines to put in tests/firms/*.json once everything is loaded.

Run with: python3 tests/make_seed.py
"""

import csv
import json
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TABLE_BY_FIRM = {"a": "ADVISOR_LAB.PUBLIC.POSITIONS", "b": "ADVISOR_LAB_B.PUBLIC.POSITIONS"}

# "offline" households are edge cases for tests/check.py only and are never loaded, so
# the demo shows only clean, realistic ones. "live" ones are already loaded: they are
# listed for the expect lines, and so that another firm's file clears out any copy.
households = [
    h
    for h in json.loads((REPO_DIR / "tests" / "households.json").read_text())
    if not h.get("offline")
]
to_load = [h for h in households if not h.get("live")]
seed_dir = REPO_DIR / "seed"
seed_dir.mkdir(exist_ok=True)


def quoted(ids):
    return ", ".join(f"'{client_id}'" for client_id in ids)


for old_file in seed_dir.glob("*.sql"):
    old_file.unlink()
sql_files = []
for firm_name, table in TABLE_BY_FIRM.items():
    own = [h for h in to_load if h["firm"] == firm_name]
    stale_ids = [h["id"] for h in own] + [h["id"] for h in households if h["firm"] != firm_name]
    lines = [
        f"-- Made-up households of firm {firm_name} for {table}. Run once as a role that can write",
        "-- to it, not the read-only service role. The DELETE comes first, so a rerun does not",
        "-- double the rows, and it also removes any copy of another firm's households.",
        f"DELETE FROM {table} WHERE CLIENT_KEY IN ({quoted(stale_ids)});",
    ]
    for household in own:
        for asset_class, value, target in household["positions"]:
            lines.append(
                f"INSERT INTO {table} (CLIENT_KEY, ASSET_CLASS, MARKET_VALUE, TARGET_PCT) "
                f"VALUES ('{household['id']}', '{asset_class}', {value}, {target});"
            )
    sql_file = seed_dir / f"{table.replace('.', '_')}.sql"
    sql_file.write_text("\n".join(lines) + "\n")
    sql_files.append(sql_file)

with open(seed_dir / "salesforce_accounts.csv", "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Name", "AccountNumber", "Firm__c"])
    for household in to_load:
        writer.writerow([household["name"], household["id"], household["firm"]])

# The relationship fields go on every household that has them, including those already loaded,
# so this file is for updating existing Accounts by AccountNumber, not for a fresh import.
with open(seed_dir / "salesforce_context.csv", "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["AccountNumber", "Last_Contact__c", "Preferred_Contact__c", "Life_Event__c"])
    for household in households:
        if "context" in household:
            context = household["context"]
            writer.writerow(
                [
                    household["id"],
                    context["last_contact"],
                    context["preferred_contact"],
                    context["life_event"] or "",
                ]
            )

print(
    "Wrote "
    + ", ".join(str(f) for f in sql_files)
    + f" and {seed_dir / 'salesforce_accounts.csv'}\n"
)
print('After loading, put these in the "expect" of each file in tests/firms:')
for firm_file in sorted((REPO_DIR / "tests" / "firms").glob("*.json")):
    limit = json.loads(firm_file.read_text())["limit_points"]
    wanted = {
        h["id"]: h["expect"]["decision"][str(limit)]
        for h in households
        if h["firm"] == firm_file.stem
    }
    print(f"  {firm_file.name} (limit {limit}): {json.dumps(wanted)}")
