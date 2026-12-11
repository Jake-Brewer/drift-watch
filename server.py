# /// script
# dependencies = ["mcp>=1.27,<2", "httpx", "snowflake-connector-python"]
# ///
"""Drift Watch MCP server: the narrow, read-only tools the AI may call.

All arithmetic and the CALL / NO CALL decision happen here, so the AI never
works out a number. The FIRM environment variable picks the firm (default "a"),
and firm.py gives that firm its own rules, sign-in settings and audit log. A
server only answers for households in its own firm's Salesforce. That keeps firms
apart only if each firm has its own org or login, which the demo does not.

A household's id is its Salesforce AccountNumber, which is also its CLIENT_KEY
in Snowflake.

Run with: uv run server.py
"""

import json
from datetime import datetime

from mcp.server.fastmcp import FastMCP

import connect
import firm

HOUSEHOLDS_QUERY = "SELECT AccountNumber, Name FROM Account ORDER BY Name"
# Each firm's Snowflake names its own table, so the name is read from that firm's settings at
# start-up: a missing or malformed name stops the server before any tool runs.
POSITIONS_QUERY = (
    "SELECT ASSET_CLASS, MARKET_VALUE, TARGET_PCT "
    f"FROM {connect.snowflake_table('positions_table')} WHERE CLIENT_KEY = ?"
)

mcp = FastMCP("drift")


# A tool's docstring is the description the AI reads, so write it for that reader.
@mcp.tool()
def list_households() -> list[dict]:
    """List every household's id and name.

    Use this to find the id that check_drift needs.
    """
    audit("list_households")
    return fetch_households()


@mcp.tool()
def check_drift(client_id: str) -> dict:
    """Check whether one household has drifted far enough from target to call.

    Returns drift_points for each asset class (positive means over target), the
    firm's limit, and a decision: CALL if any asset class is more than the limit
    off target, otherwise NO CALL. NO DATA means the id has no positions.
    UNKNOWN HOUSEHOLD means the id is not one of this firm's households.
    DATA ERROR means the household's positions are inconsistent, and a reason
    is returned: report DATA ERROR and its reason as given; make no guess.
    Report these numbers as given; do not recalculate them.
    """
    audit("check_drift", client_id)
    # The id comes from the AI, so check it against this firm's own list before using it.
    # A second lock: each firm's own credentials are the first. Salesforce is one shared login in
    # the demo, so this check does not keep the firms' household lists apart there.
    if client_id not in {household["id"] for household in fetch_households()}:
        return {"id": client_id, "decision": "UNKNOWN HOUSEHOLD"}

    positions = connect.query_snowflake(POSITIONS_QUERY, client_id)
    if not positions:
        return {"id": client_id, "decision": "NO DATA"}

    # Bad data is reported as an answer, so one household cannot break the whole review.
    try:
        drift_points = drift_by_asset_class(positions)
    except ValueError as error:
        return {"id": client_id, "decision": "DATA ERROR", "reason": str(error)}

    limit = firm.RULES["limit_points"]
    needs_call = any(abs(points) > limit for points in drift_points.values())
    return {
        "id": client_id,
        "drift_points": drift_points,
        "limit": limit,
        "decision": "CALL" if needs_call else "NO CALL",
    }


def fetch_households():
    """Return this firm's households, as the id and name for each."""
    records = connect.query_salesforce(HOUSEHOLDS_QUERY)
    return [{"id": record["AccountNumber"], "name": record["Name"]} for record in records]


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
    """Append a line to this firm's audit log: when, firm, which tool, which household."""
    firm.LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(firm.LOG_FILE, "a") as log_file:
        log_file.write(
            f"{datetime.now():%Y-%m-%d %H:%M:%S} {firm.NAME} {tool} {json.dumps(client_id)}\n"
        )


if __name__ == "__main__":
    mcp.run()
