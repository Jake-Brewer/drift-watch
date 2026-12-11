# /// script
# dependencies = ["mcp>=1.27,<2", "httpx", "snowflake-connector-python"]
# ///
"""Drift Watch MCP server: the narrow, read-only tools the AI may call.

All arithmetic and the CALL / NO CALL decision happen here, so the AI never
works out a number. The FIRM environment variable picks whose rules apply, by
naming a file in firms/ (default "a").

A household's id is its Salesforce AccountNumber, which is also its CLIENT_KEY
in Snowflake.

Run with: uv run server.py
"""

import json
import os
from datetime import datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP

import connect

REPO_DIR = Path(__file__).parent
AUDIT_LOG = REPO_DIR / "log" / "calls.log"

# Read at start-up: a missing file or invalid JSON stops the server right away.
FIRM_FILE = REPO_DIR / "firms" / f"{os.environ.get('FIRM', 'a')}.json"
FIRM = json.loads(FIRM_FILE.read_text())

HOUSEHOLDS_QUERY = "SELECT AccountNumber, Name FROM Account ORDER BY Name"
POSITIONS_QUERY = (
    "SELECT ASSET_CLASS, MARKET_VALUE, TARGET_PCT "
    "FROM ADVISOR_LAB.PUBLIC.POSITIONS WHERE CLIENT_KEY = ?"
)

mcp = FastMCP("drift")


# A tool's docstring is the description the AI reads, so write it for that reader.
@mcp.tool()
def list_households() -> list[dict]:
    """List every household's id and name.

    Use this to find the id that check_drift needs.
    """
    audit("list_households")
    records = connect.query_salesforce(HOUSEHOLDS_QUERY)
    return [{"id": record["AccountNumber"], "name": record["Name"]} for record in records]


@mcp.tool()
def check_drift(client_id: str) -> dict:
    """Check whether one household has drifted far enough from target to call.

    Returns drift_points for each asset class (positive means over target), the
    firm's limit, and a decision: CALL if any asset class is more than the limit
    off target, otherwise NO CALL. NO DATA means the id has no positions.
    Report these numbers as given; do not recalculate them.
    """
    audit("check_drift", client_id)
    positions = connect.query_snowflake(POSITIONS_QUERY, client_id)
    if not positions:
        return {"id": client_id, "decision": "NO DATA"}

    # Bad data is reported as an answer, so one household cannot break the whole review.
    try:
        drift_points = drift_by_asset_class(positions)
    except ValueError as error:
        return {"id": client_id, "decision": "DATA ERROR", "reason": str(error)}

    limit = FIRM["limit_points"]
    needs_call = any(abs(points) > limit for points in drift_points.values())
    return {
        "id": client_id,
        "drift_points": drift_points,
        "limit": limit,
        "decision": "CALL" if needs_call else "NO CALL",
    }


def drift_by_asset_class(positions):
    """Return how many points each asset class is over (+) or under (-) target.

    `positions` holds (asset_class, market_value, target_pct) rows. A class may
    have several rows (one per holding); their values are added together, and
    they share one target. Drift is rounded to four decimals, and the decision
    is made on that rounded number.

    Raises ValueError if the values do not total more than zero, or if rows of
    one asset class disagree on the target.
    """
    total_value = sum(float(market_value) for _, market_value, _ in positions)
    if total_value <= 0:
        raise ValueError("positions total zero")

    value_by_class = {}
    target_by_class = {}
    for asset_class, market_value, target_pct in positions:
        value_by_class[asset_class] = value_by_class.get(asset_class, 0) + float(market_value)
        target = float(target_pct)
        # The first row sets the class's target; any later row must agree with it.
        if target_by_class.setdefault(asset_class, target) != target:
            raise ValueError(f"{asset_class} has more than one target")
    return {
        asset_class: round(value / total_value * 100 - target_by_class[asset_class], 4)
        for asset_class, value in value_by_class.items()
    }


def audit(tool, client_id=""):
    """Append a line to the audit log: when, which tool, which household."""
    AUDIT_LOG.parent.mkdir(exist_ok=True)
    with open(AUDIT_LOG, "a") as log_file:
        log_file.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {tool} {json.dumps(client_id)}\n")


if __name__ == "__main__":
    mcp.run()
