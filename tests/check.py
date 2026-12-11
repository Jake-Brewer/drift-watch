# /// script
# dependencies = ["mcp>=1.27,<2", "httpx", "snowflake-connector-python"]
# ///
"""Offline check of the drift decision against the made-up households in households.json.

Nothing here touches Salesforce or Snowflake: both are replaced with the fixture
data. Each firm is checked in its own process, because a server is one firm for
its whole life. For each firm this checks that:

  - its households get the decision and drift worked out in households.json, at its
    own limit and at any other limit the fixture lists;
  - an id belonging to another firm, or to nobody, gets UNKNOWN HOUSEHOLD;
  - every household that make_seed.py would load is a clean demo case: CALL or
    NO CALL, and at least DEMO_MARGIN points from the limit, so the live demo
    never shows an error or a coin-flip.

The fake Salesforce returns only the firm's own households, as connect.query_accounts
does with its firm filter; that filter is tested against real data by
setup/check_isolation.py.

Run with: uv run tests/check.py
"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TOLERANCE = 5e-5  # drift is rounded to four decimals
DEMO_MARGIN = 0.25  # points between a demo household's biggest drift and the limit


def check_firm(firm_name):
    """Run every check for one firm; return a list of failure messages."""
    settings_root = Path(tempfile.mkdtemp())
    for name in (path.stem for path in (REPO_DIR / "firms").glob("*.json")):
        (settings_root / name).mkdir()
        (settings_root / name / "snowflake.json").write_text(
            '{"positions_table": "TEST.PUBLIC.POSITIONS"}'
        )
    os.environ["ADVISOR_CONFIG_DIR"] = str(settings_root)
    os.environ["FIRM"] = firm_name
    sys.path.insert(0, str(REPO_DIR))

    import httpx

    import connect
    import firm
    import server

    households = json.loads((REPO_DIR / "tests" / "households.json").read_text())
    by_id = {household["id"]: household for household in households}
    own = [h for h in households if h["firm"] == firm_name]
    own_limit = firm.RULES["limit_points"]

    salesforce_field = {
        "AccountNumber": lambda h: h["id"],
        "Name": lambda h: h["name"],
        "Last_Contact__c": lambda h: h.get("context", {}).get("last_contact"),
        "Preferred_Contact__c": lambda h: h.get("context", {}).get("preferred_contact"),
        "Life_Event__c": lambda h: h.get("context", {}).get("life_event"),
    }
    connect.query_accounts = lambda *fields: [
        {field: salesforce_field[field](h) for field in fields} for h in own
    ]
    connect.query_snowflake = lambda sql, client_id: [
        tuple(p) for p in by_id.get(client_id, {"positions": []})["positions"]
    ]
    server.audit = lambda *args, **kwargs: None  # keep the real audit log clean

    failures = []
    for household in own:
        expect = household["expect"]
        for limit in sorted(int(key) for key in expect["decision"]):
            firm.RULES["limit_points"] = limit
            result = server.check_drift(household["id"])
            problems = []
            if result["decision"] != expect["decision"][str(limit)]:
                problems.append(f"decision {result['decision']!r}")
            for asset_class, wanted in expect.get("drift", {}).items():
                got = result.get("drift_points", {}).get(asset_class)
                if got is None or abs(got - wanted) > TOLERANCE:
                    problems.append(f"{asset_class} drift {got!r}, wanted {wanted}")
            if "reason" in expect and result.get("reason") != expect["reason"]:
                problems.append(f"reason {result.get('reason')!r}")
            if problems:
                failures.append(f"{household['id']} at limit {limit}: " + "; ".join(problems))
        firm.RULES["limit_points"] = own_limit

        if not household.get("offline"):
            decision = expect["decision"].get(str(own_limit))
            biggest = max(abs(points) for points in expect.get("drift", {}).values())
            if decision not in ("CALL", "NO CALL"):
                failures.append(f"{household['id']}: a demo household must be CALL or NO CALL")
            elif abs(biggest - own_limit) < DEMO_MARGIN:
                failures.append(f"{household['id']}: drift {biggest} is too close to {own_limit}")

    others = [h["id"] for h in households if h["firm"] != firm_name] + ["C999"]
    for client_id in others:
        decision = server.check_drift(client_id)["decision"]
        if decision != "UNKNOWN HOUSEHOLD":
            failures.append(f"{client_id}: firm {firm_name} answered {decision!r}")
        status = server.client_context(client_id)["status"]
        if status != "UNKNOWN HOUSEHOLD":
            failures.append(f"{client_id}: firm {firm_name} client_context answered {status!r}")

    # client_context returns each household's own notes, with the day count worked out in code.
    server.date = type("FixedDate", (date,), {"today": staticmethod(lambda: date(2026, 12, 1))})
    for household in own:
        wanted = household.get("context")
        got = server.client_context(household["id"])
        if wanted is None:
            continue
        last = date.fromisoformat(wanted["last_contact"])
        expected = {
            "status": "OK",
            "last_contact": wanted["last_contact"],
            "preferred_contact": wanted["preferred_contact"],
            "life_event": wanted["life_event"],
            "days_since_contact": (date(2026, 12, 1) - last).days,
        }
        for key, value in expected.items():
            if got.get(key) != value:
                failures.append(
                    f"{household['id']} context {key}: {got.get(key)!r}, wanted {value!r}"
                )

    # Missing Salesforce fields must not break anything else.
    def broken(*fields):
        raise httpx.HTTPStatusError("400", request=None, response=None)

    connect.query_accounts = broken
    if server.client_context(own[0]["id"])["status"] != "NO CONTEXT":
        failures.append("client_context should report NO CONTEXT when the fields are missing")

    print(f"firm {firm_name}: {len(own)} households and {len(others)} foreign ids")
    return failures


if __name__ == "__main__":
    if len(sys.argv) == 2:
        problems = check_firm(sys.argv[1])
        for line in problems:
            print("FAIL", line)
        sys.exit(1 if problems else 0)

    firm_names = sorted(path.stem for path in (REPO_DIR / "firms").glob("*.json"))
    failed = False
    for firm_name in firm_names:
        run = subprocess.run([sys.executable, __file__, firm_name], capture_output=True, text=True)
        print(run.stdout, end="")
        if run.returncode:
            failed = True
            print(run.stderr[-800:], end="")
    print("FAILED" if failed else "PASSED")
    sys.exit(1 if failed else 0)
