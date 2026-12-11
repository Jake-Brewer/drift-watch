# /// script
# dependencies = ["mcp>=1.27,<2", "httpx", "snowflake-connector-python"]
# ///
"""Offline check of the drift decision against the made-up households in households.json.

Nothing here touches Salesforce or Snowflake: both queries are replaced with the
fixture data. Each household is checked at every firm limit its "decision" lists
(the limits come from firms/*.json, so a firm with a new limit needs a new entry).

Run with: uv run tests/check.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TOLERANCE = 5e-5  # drift is rounded to four decimals

# firm.py reads these at import, so set them first. The fake folder only needs
# the table name; the real sign-in settings are never read.
settings_root = Path(tempfile.mkdtemp())
(settings_root / "a").mkdir()
(settings_root / "a" / "snowflake.json").write_text('{"positions_table": "TEST.PUBLIC.POSITIONS"}')
os.environ["ADVISOR_CONFIG_DIR"] = str(settings_root)
os.environ["FIRM"] = "a"
sys.path.insert(0, str(REPO_DIR))

import connect  # noqa: E402
import firm  # noqa: E402
import server  # noqa: E402

households = json.loads((REPO_DIR / "tests" / "households.json").read_text())
by_id = {household["id"]: household for household in households}

connect.query_accounts = lambda *fields: [
    {"AccountNumber": h["id"], "Name": h["name"]} for h in households
]
connect.query_snowflake = lambda sql, client_id: [tuple(p) for p in by_id[client_id]["positions"]]
server.audit = lambda *args, **kwargs: None  # keep the real audit log clean

limits = sorted(
    {json.loads(path.read_text())["limit_points"] for path in (REPO_DIR / "firms").glob("*.json")}
)

failures = []
checked = 0
for household in households:
    expect = household["expect"]
    for limit in limits:
        if str(limit) not in expect["decision"]:
            continue
        firm.RULES["limit_points"] = limit
        result = server.check_drift(household["id"])
        checked += 1
        problems = []
        if result["decision"] != expect["decision"][str(limit)]:
            problems.append(f"decision {result['decision']!r}")
        if "drift" in expect:
            for asset_class, wanted in expect["drift"].items():
                got = result.get("drift_points", {}).get(asset_class)
                if got is None or abs(got - wanted) > TOLERANCE:
                    problems.append(f"{asset_class} drift {got!r}, wanted {wanted}")
        if "reason" in expect and result.get("reason") != expect["reason"]:
            problems.append(f"reason {result.get('reason')!r}")
        if problems:
            failures.append(f"{household['id']} at limit {limit}: " + "; ".join(problems))

unknown = server.check_drift("C999")["decision"]
if unknown != "UNKNOWN HOUSEHOLD":
    failures.append(f"C999: decision {unknown!r}, wanted 'UNKNOWN HOUSEHOLD'")

print(f"{checked} household checks across limits {limits}, plus an unknown id")
for line in failures:
    print("FAIL", line)
print("FAILED" if failures else "PASSED")
sys.exit(1 if failures else 0)
