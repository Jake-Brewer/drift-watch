"""Which firm this server runs for, and everything that must stay separate per firm.

The FIRM environment variable (default "a") names the firm. From that one name come
all of the firm's own places:

    <settings>/<firm>/firm.json    its rules, such as limit_points
    <settings>/<firm>/             its sign-in settings, see connect.py
    log/<firm>/calls.log           its audit log

so one firm's server does not read another firm's rules or credentials, or write to its
log, unless a file is deliberately linked to another's (the demo does this for Salesforce
only). <settings> is ~/.config/advisor-desk unless ADVISOR_CONFIG_DIR names another.

The rules live with the firm, not in the shared package, so installing the plugin gives
a firm no other firm's rules. The package holds only firms/template.json, to copy.
"""

import json
import math
import os
import re
from pathlib import Path

# Lower-case letters, digits, - and _ only. This also stops a name like "../x" from
# reaching folders outside <settings>, and makes the name safe in a Salesforce query.
NAME_PATTERN = re.compile(r"[a-z0-9_-]+")

REPO_DIR = Path(__file__).parent
TEMPLATE_FILE = REPO_DIR / "firms" / "template.json"
SETTINGS_ROOT = Path(
    os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk"
)

NAME = os.environ.get("FIRM", "a")

# Anything wrong stops the server at start-up: it must not guess a firm or a limit.
if not NAME_PATTERN.fullmatch(NAME):
    raise SystemExit(
        f"Firm name {NAME!r} is not allowed. Use lower-case letters, digits, - or _ only."
    )

CONFIG_DIR = SETTINGS_ROOT / NAME
RULES_FILE = CONFIG_DIR / "firm.json"
if not CONFIG_DIR.is_dir():
    raise SystemExit(
        f"No settings folder for firm {NAME!r}: expected {CONFIG_DIR}. "
        f"Make it, then copy {TEMPLATE_FILE} to {RULES_FILE} and set limit_points."
    )
if not RULES_FILE.is_file():
    raise SystemExit(
        f"No rules for firm {NAME!r}: copy {TEMPLATE_FILE} to {RULES_FILE} and set limit_points."
    )

try:
    RULES = json.loads(RULES_FILE.read_text())
except json.JSONDecodeError as error:
    raise SystemExit(f"{RULES_FILE} is not valid JSON: {error}") from None

_limit = RULES.get("limit_points") if isinstance(RULES, dict) else None
if (
    isinstance(_limit, bool)
    or not isinstance(_limit, (int, float))
    or not math.isfinite(_limit)
    or _limit <= 0
):
    raise SystemExit(f"{RULES_FILE} needs limit_points, a number above zero (got {_limit!r}).")

LOG_FILE = REPO_DIR / "log" / NAME / "calls.log"
