"""Made-up firms and households, and the real server code running on them.

Shared by check.py, fake_server.py and demo/sharing.py, and ready for any other script
that needs the real tools on made-up data. Nothing here touches Salesforce, Snowflake or
the real audit log. From the real settings folders, real_limit reads one number:
limit_points in a firm's firm.json.

    firms/<firm>.json    a made-up firm: its limit_points and the demo's answer key
    households.json      made-up households, each tagged with its firm
"""

import atexit
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_DIR = TESTS_DIR.parent
FIRMS_DIR = TESTS_DIR / "firms"
HOUSEHOLDS_FILE = TESTS_DIR / "households.json"
# Read at import, before start_firm points ADVISOR_CONFIG_DIR at a scratch folder.
REAL_SETTINGS_ROOT = Path(
    os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk"
)

# What the fake Salesforce returns for each Account field connect.query_accounts may ask for.
SALESFORCE_FIELD = {
    "AccountNumber": lambda h: h["id"],
    "Name": lambda h: h["name"],
    "Last_Contact__c": lambda h: h.get("context", {}).get("last_contact"),
    "Preferred_Contact__c": lambda h: h.get("context", {}).get("preferred_contact"),
    "Life_Event__c": lambda h: h.get("context", {}).get("life_event"),
}


def firm_names():
    """The made-up firms, one per file in tests/firms."""
    return sorted(path.stem for path in FIRMS_DIR.glob("*.json"))


def real_limit(firm_name):
    """limit_points in the firm's real firm.json, or None if it has none. Reads nothing else."""
    rules_file = REAL_SETTINGS_ROOT / firm_name / "firm.json"
    if not rules_file.is_file():
        return None
    return json.loads(rules_file.read_text()).get("limit_points")


def load_households(include_offline=True):
    """The made-up households. Offline ones are edge cases never loaded into a real system."""
    households = json.loads(HOUSEHOLDS_FILE.read_text())
    return [h for h in households if include_offline or not h.get("offline")]


def make_settings():
    """Make a scratch settings folder for every made-up firm and return its root.

    Each firm gets its firm.json from tests/firms and a snowflake.json that only names a
    table. Sign-in settings are never read, because the fakes below replace both systems.
    The folder is removed when the process exits.
    """
    root = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, root, True)
    for name in firm_names():
        (root / name).mkdir()
        shutil.copyfile(FIRMS_DIR / f"{name}.json", root / name / "firm.json")
        (root / name / "snowflake.json").write_text('{"positions_table": "TEST.PUBLIC.POSITIONS"}')
    return root


def start_firm(firm_name, limit_points=None):
    """Import the real connect, firm and server modules as firm_name, on scratch settings.

    A server is one firm for its whole life, so call this once per process. The audit
    log goes to the scratch folder, which keeps the real one clean. limit_points, if
    given, replaces the limit in the scratch firm.json, as a firm would edit its own.
    Returns (connect, firm, server).
    """
    settings_root = make_settings()
    if limit_points is not None:
        rules_file = settings_root / firm_name / "firm.json"
        rules = json.loads(rules_file.read_text())
        rules["limit_points"] = limit_points
        rules_file.write_text(json.dumps(rules))
    os.environ["ADVISOR_CONFIG_DIR"] = str(settings_root)
    os.environ["FIRM"] = firm_name
    sys.path.insert(0, str(REPO_DIR))

    import connect
    import firm
    import server

    firm.LOG_FILE = settings_root / "calls.log"
    return connect, firm, server


def fake_systems(connect, households, firm_name, leaky=False):
    """Replace Salesforce and Snowflake with `households`.

    The fake Salesforce returns only firm_name's households, as connect.query_accounts
    does with its firm filter. leaky=True drops that filter, so a test can prove it
    notices a leak. The fake Snowflake answers for any household in the list.
    """
    by_id = {h["id"]: h for h in households}
    connect.query_accounts = lambda *fields: [
        {field: SALESFORCE_FIELD[field](h) for field in fields}
        for h in households
        if leaky or h["firm"] == firm_name
    ]
    connect.query_snowflake = lambda sql, client_id: [
        tuple(p) for p in by_id.get(client_id, {"positions": []})["positions"]
    ]
